"""
API-эндпоинты мультиагентной системы.

POST /api/v1/ai/agent/run/                  — запуск нового pipeline
GET  /api/v1/ai/agent/<pipeline_id>/status/ — текущий статус и шаги (polling fallback)
GET  /api/v1/ai/agent/<pipeline_id>/stream/ — SSE-поток обновлений статуса (primary)
POST /api/v1/ai/agent/<pipeline_id>/reply/  — ответ пользователя на вопросы Diagnost
GET  /api/v1/ai/agent/<pipeline_id>/result/ — итоговый результат (только COMPLETED)
POST /api/v1/ai/agent/<pipeline_id>/cancel/ — принудительная отмена (RUNNING/AWAITING_REPLY → FAILED)

Архитектура фонового выполнения
---------------------------------
Этапы уточнения задачи (Diagnost / RequirementAuditor) выполняются синхронно —
они занимают секунды и требуют немедленного ответа пользователю.

Основной pipeline (10+ агентов, 30-120 сек) выполняется в фоне:
- При реальном брокере (Redis / sqla+postgresql) — в Celery-воркере.
- При CELERY_BROKER_URL=memory:// (dev/Replit без Redis) — в daemon-потоке
  внутри того же процесса Django, чтобы задача не терялась при отсутствии
  отдельного воркера.
- POST /run/ возвращает 202 Accepted + pipeline_id, когда pipeline запущен в фон.
- POST /run/ возвращает 200 OK + вопросы, когда нужны уточнения (AWAITING_REPLY).
- POST /reply/ аналогично: 202 после финального запуска, 200 при новых вопросах.
- GET /status/ опрашивается клиентом (polling) до появления статуса COMPLETED/FAILED.
- GET /stream/ — SSE-поток: клиент подключается и получает push-обновления каждые
  ~1.5 сек до завершения pipeline; при COMPLETED/FAILED соединение закрывается.
  Аутентификация — JWT-токен в query-параметре ?token= (EventSource не поддерживает
  кастомные заголовки). Polling-эндпоинт /status/ остаётся как fallback.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Generator

from django.conf import settings
from django.db.models import Q
from django.http import StreamingHttpResponse
from django.views import View
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from ai_assistant.agents.router import RouterService
from ai_assistant.models import AgentPipeline, AgentStep
from network.permissions import IsAuthenticatedOrgActive

_logger = logging.getLogger(__name__)

_TERMINAL_STATUSES: frozenset[str] = frozenset(
    {AgentPipeline.Status.COMPLETED, AgentPipeline.Status.FAILED}
)


class AgentStreamView(View):
    """
    GET /api/v1/ai/agent/<pipeline_id>/stream/?token=<jwt_access_token>

    Server-Sent Events endpoint that pushes pipeline status + step updates in
    real time.  The stream closes automatically when the pipeline reaches
    COMPLETED or FAILED, so the client does not need to poll.

    Auth: JWT access token in the ``?token=`` query parameter.  The browser's
    EventSource API cannot send custom headers, so the token must be passed as
    a URL query parameter.  The existing GET /status/ polling endpoint remains
    fully functional as a fallback.

    Response format — one ``data:`` event per tick (JSON):
        {
          "id": <int>,
          "status": "<str>",
          "result": "<str> | null",
          "updated_at": "<ISO-8601>",
          "steps": [{"id", "agent_name", "status", "output",
                     "order", "created_at", "completed_at"}, ...]
        }

    Special events:
        event: error   — authentication / not-found errors
        event: timeout — stream closed because MAX_DURATION elapsed
    """

    _POLL_INTERVAL: float = 1.5
    _MAX_DURATION: float = 600.0

    def get(self, request: Request, pipeline_id: int) -> StreamingHttpResponse:  # type: ignore[override]
        token_str = request.GET.get("token", "").strip()
        if not token_str:
            return self._error_response("Unauthorized: missing token", 401)

        try:
            token = AccessToken(token_str)  # type: ignore[arg-type]
            user_id: int = token["user_id"]
        except (TokenError, KeyError):
            return self._error_response("Unauthorized: invalid token", 401)

        try:
            AgentPipeline.objects.get(pk=pipeline_id, created_by_id=user_id)
        except AgentPipeline.DoesNotExist:
            return self._error_response("Not found", 404)

        response = StreamingHttpResponse(
            streaming_content=self._event_stream(pipeline_id, user_id),
            content_type="text/event-stream; charset=utf-8",
        )
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response

    @staticmethod
    def _error_response(detail: str, http_status: int) -> StreamingHttpResponse:
        payload = json.dumps({"detail": detail})

        def _gen() -> Generator[str, None, None]:
            yield f"event: error\ndata: {payload}\n\n"

        resp = StreamingHttpResponse(
            streaming_content=_gen(),
            content_type="text/event-stream; charset=utf-8",
        )
        resp.status_code = http_status
        resp["Cache-Control"] = "no-cache"
        return resp

    def _event_stream(self, pipeline_id: int, user_id: int) -> Generator[str, None, None]:
        """Generator: yields SSE data events until terminal state or timeout."""
        deadline = time.monotonic() + self._MAX_DURATION

        while time.monotonic() < deadline:
            try:
                pipeline = AgentPipeline.objects.prefetch_related("steps").get(
                    pk=pipeline_id, created_by_id=user_id
                )
            except AgentPipeline.DoesNotExist:
                payload = json.dumps({"detail": "Pipeline not found"})
                yield f"event: error\ndata: {payload}\n\n"
                return

            steps = [
                {
                    "id": step.id,
                    "agent_name": step.agent_name,
                    "status": step.status,
                    "output": step.output or None,
                    "order": step.order,
                    "created_at": step.created_at.isoformat(),
                    "completed_at": (
                        step.completed_at.isoformat() if step.completed_at else None
                    ),
                }
                for step in pipeline.steps.all()
            ]
            data = {
                "id": pipeline.pk,
                "status": pipeline.status,
                "result": pipeline.result or None,
                "updated_at": pipeline.updated_at.isoformat(),
                "steps": steps,
            }
            yield f"data: {json.dumps(data)}\n\n"

            if pipeline.status in _TERMINAL_STATUSES:
                _logger.debug(
                    "SSE: pipeline %s reached %s — closing stream",
                    pipeline_id,
                    pipeline.status,
                )
                return

            time.sleep(self._POLL_INTERVAL)

        timeout_payload = json.dumps({"detail": "Stream timed out"})
        yield f"event: timeout\ndata: {timeout_payload}\n\n"


class AgentRunRequestSerializer(serializers.Serializer):
    task = serializers.CharField(
        max_length=4000,
        help_text="Задача пользователя, которую выполнит мультиагентная система.",
    )


class AgentStepSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentStep
        fields = ["id", "agent_name", "status", "output", "order", "created_at", "completed_at"]


class AgentPipelineSerializer(serializers.ModelSerializer):
    steps = AgentStepSerializer(many=True, read_only=True)

    class Meta:
        model = AgentPipeline
        fields = [
            "id",
            "task",
            "status",
            "result",
            "created_at",
            "updated_at",
            "steps",
        ]


class AgentPipelineListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for the history list — no steps, no result payload."""

    class Meta:
        model = AgentPipeline
        fields = ["id", "task", "status", "created_at", "updated_at"]


class AgentReplyRequestSerializer(serializers.Serializer):
    reply = serializers.CharField(
        max_length=4000,
        help_text="Ответ пользователя на уточняющие вопросы агента Diagnost.",
    )


def _run_pipeline_in_thread(pipeline_id: int) -> None:
    """Выполнить pipeline в daemon-потоке (используется при broker=memory://).

    Загружает AgentPipeline по id и запускает _execute_pipeline.
    При ошибке помечает pipeline как FAILED.
    """
    from ai_assistant.agents.router import RouterService  # noqa: PLC0415
    from ai_assistant.models import AgentPipeline as AgentPipelineModel  # noqa: PLC0415

    _logger.info("Thread: starting pipeline %s", pipeline_id)
    try:
        pipeline = AgentPipelineModel.objects.get(pk=pipeline_id)
    except AgentPipelineModel.DoesNotExist:
        _logger.error("Thread: pipeline %s not found — skipping", pipeline_id)
        return

    try:
        RouterService()._execute_pipeline(pipeline)
        _logger.info("Thread: pipeline %s completed with status %s", pipeline_id, pipeline.status)
    except Exception as exc:
        _logger.exception("Thread: pipeline %s failed unexpectedly", pipeline_id)
        try:
            pipeline.refresh_from_db()
            if pipeline.status not in (
                AgentPipelineModel.Status.COMPLETED,
                AgentPipelineModel.Status.FAILED,
            ):
                pipeline.status = AgentPipelineModel.Status.FAILED
                pipeline.result = f"Ошибка выполнения: {exc}"
                pipeline.save(update_fields=["status", "result"])
        except Exception:
            _logger.exception("Thread: could not mark pipeline %s as FAILED", pipeline_id)


def _dispatch_pipeline(pipeline: AgentPipeline) -> None:
    """Отправить pipeline в фоновое выполнение.

    Стратегия выбирается по значению CELERY_BROKER_URL:
    - memory:// (dev/Replit без отдельного воркера) → daemon-поток в текущем
      процессе Django.  Поток является daemon, поэтому не блокирует завершение
      процесса.  Ошибки запуска потока propagate-ятся наверх.
    - Любой другой брокер (Redis, sqla+…) → Celery run_pipeline_task.delay().
      Исключение от delay() намеренно propagate-ируется наверх: view-обработчик
      поймает его, залогирует ERROR и вернёт 500 с понятным сообщением.
    """
    broker_url: str = getattr(settings, "CELERY_BROKER_URL", "memory://")

    if broker_url.startswith("memory://"):
        _logger.debug(
            "broker=memory://, dispatching pipeline %s via background thread",
            pipeline.pk,
        )
        t = threading.Thread(
            target=_run_pipeline_in_thread,
            args=(pipeline.pk,),
            daemon=True,
            name=f"pipeline-{pipeline.pk}",
        )
        t.start()
        return

    from ai_assistant.tasks import run_pipeline_task  # noqa: PLC0415

    run_pipeline_task.delay(pipeline.pk)


_ACTIVE_STATUSES = {AgentPipeline.Status.RUNNING, AgentPipeline.Status.AWAITING_REPLY}
# Только по-настоящему выполняющиеся задачи нельзя удалять.
# AWAITING_REPLY — пайплайн ждёт пользователя и может быть удалён/отменён в любой момент.
_UNDELETABLE_STATUSES = {AgentPipeline.Status.RUNNING}


class AgentListView(APIView):
    """
    GET  /api/v1/ai/agent/ — история запусков пользователя.
    DELETE /api/v1/ai/agent/ — массовое удаление всех pipeline пользователя,
        кроме активно выполняющихся (RUNNING).
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="История запусков мультиагентного pipeline",
        parameters=[
            OpenApiParameter(
                name="status",
                description="Фильтр по статусу (PENDING, RUNNING, AWAITING_REPLY, COMPLETED, FAILED).",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                name="search",
                description="Поиск по тексту задачи (task).",
                required=False,
                type=str,
            ),
        ],
        responses={
            status.HTTP_200_OK: OpenApiResponse(
                description="Список pipeline пользователя (без шагов), от новых к старым."
            ),
        },
    )
    def get(self, request: Request) -> Response:
        qs = (
            AgentPipeline.objects.filter(created_by=request.user)
            .order_by("-created_at")
            .only("id", "task", "status", "created_at", "updated_at")
        )

        status_filter = request.query_params.get("status", "").strip().upper()
        if status_filter:
            valid_statuses = {s.value for s in AgentPipeline.Status}
            if status_filter in valid_statuses:
                qs = qs.filter(status=status_filter)

        search = request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(Q(task__icontains=search))

        serializer = AgentPipelineListSerializer(qs, many=True)
        return Response(serializer.data)

    @extend_schema(
        operation_id="ai_agent_history_delete",
        summary="Удалить всю историю pipeline пользователя",
        responses={
            status.HTTP_200_OK: OpenApiResponse(
                description="Количество удалённых записей. Только RUNNING pipeline не удаляются."
            ),
        },
    )
    def delete(self, request: Request) -> Response:
        qs = (
            AgentPipeline.objects.filter(created_by=request.user)
            .exclude(status__in=_UNDELETABLE_STATUSES)
        )
        pipeline_count = qs.count()
        qs.delete()
        return Response({"deleted": pipeline_count}, status=status.HTTP_200_OK)


class AgentDeleteView(APIView):
    """
    DELETE /api/v1/ai/agent/<pipeline_id>/

    Удаляет одну запись истории pipeline. Только владелец может удалить свою запись.
    Нельзя удалить pipeline в статусе RUNNING — вернёт 409.
    AWAITING_REPLY можно удалить (пользователь отказывается отвечать).
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        operation_id="ai_agent_delete_by_id",
        summary="Удалить запись pipeline из истории",
        responses={
            status.HTTP_204_NO_CONTENT: OpenApiResponse(description="Pipeline удалён."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Pipeline не найден."),
            status.HTTP_409_CONFLICT: OpenApiResponse(
                description="Нельзя удалить pipeline в статусе RUNNING."
            ),
        },
    )
    def delete(self, request: Request, pipeline_id: int) -> Response:
        try:
            pipeline = AgentPipeline.objects.get(pk=pipeline_id, created_by=request.user)
        except AgentPipeline.DoesNotExist:
            return Response(
                {"detail": "Pipeline не найден."}, status=status.HTTP_404_NOT_FOUND
            )

        if pipeline.status in _UNDELETABLE_STATUSES:
            return Response(
                {
                    "detail": (
                        f"Нельзя удалить pipeline в статусе {pipeline.status} — дождитесь завершения."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

        pipeline.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AgentRunView(APIView):
    """
    POST /api/v1/ai/agent/run/

    Создаёт новый AgentPipeline и запускает мультиагентную цепочку.

    Если задача требует уточнений — выполняет диалог с Diagnost синхронно
    и возвращает 200 с вопросами (статус AWAITING_REPLY).

    Если задача полная — отправляет pipeline в фоновый Celery-воркер
    и немедленно возвращает 202 Accepted с pipeline_id.
    Клиент опрашивает GET /status/ до завершения.
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Запустить мультиагентный pipeline",
        request=AgentRunRequestSerializer,
        responses={
            status.HTTP_200_OK: OpenApiResponse(
                description="Pipeline ожидает уточнений от пользователя (AWAITING_REPLY)."
            ),
            status.HTTP_202_ACCEPTED: OpenApiResponse(
                description="Pipeline принят и запущен в фоне. Опрашивайте /status/ для отслеживания."
            ),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Ошибка валидации."),
        },
    )
    def post(self, request: Request) -> Response:
        ser = AgentRunRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        task = ser.validated_data["task"]

        pipeline = AgentPipeline.objects.create(
            task=task,
            status=AgentPipeline.Status.PENDING,
            created_by=request.user,
        )

        router = RouterService()
        try:
            result = router.start(pipeline, user=request.user)
        except Exception as exc:
            _logger.exception("RouterService.start failed for pipeline %s", pipeline.pk)
            pipeline.status = AgentPipeline.Status.FAILED
            pipeline.result = str(exc)
            pipeline.save(update_fields=["status", "result"])
            return Response(
                {
                    "pipeline_id": pipeline.pk,
                    "status": pipeline.status,
                    "detail": "Ошибка запуска pipeline.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        if result["status"] == AgentPipeline.Status.AWAITING_REPLY:
            return Response(
                {
                    "pipeline_id": pipeline.pk,
                    "status": result["status"],
                    "message": result.get("message", ""),
                    "questions": result.get("questions", []),
                },
                status=status.HTTP_200_OK,
            )

        try:
            _dispatch_pipeline(pipeline)
        except Exception:
            _logger.error(
                "Failed to dispatch pipeline %s to broker.",
                pipeline.pk,
                exc_info=True,
            )
            pipeline.status = AgentPipeline.Status.FAILED
            pipeline.result = "Dispatch error — task could not be queued."
            pipeline.save(update_fields=["status", "result"])
            return Response(
                {
                    "pipeline_id": pipeline.pk,
                    "status": AgentPipeline.Status.FAILED,
                    "detail": "Не удалось поставить задачу в очередь. Попробуйте позже.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return Response(
            {
                "pipeline_id": pipeline.pk,
                "status": AgentPipeline.Status.RUNNING,
                "message": "Pipeline запущен в фоне. Используйте /status/ для отслеживания.",
            },
            status=status.HTTP_202_ACCEPTED,
        )


class AgentStatusView(APIView):
    """
    GET /api/v1/ai/agent/<pipeline_id>/status/

    Возвращает текущий статус pipeline и список всех шагов.
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Статус и шаги мультиагентного pipeline",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Статус pipeline и список шагов."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Pipeline не найден."),
        },
    )
    def get(self, request: Request, pipeline_id: int) -> Response:
        try:
            pipeline = AgentPipeline.objects.prefetch_related("steps").get(
                pk=pipeline_id, created_by=request.user
            )
        except AgentPipeline.DoesNotExist:
            return Response(
                {"detail": "Pipeline не найден."}, status=status.HTTP_404_NOT_FOUND
            )

        serializer = AgentPipelineSerializer(pipeline)
        return Response(serializer.data)


class AgentReplyView(APIView):
    """
    POST /api/v1/ai/agent/<pipeline_id>/reply/

    Принимает ответ пользователя на вопросы Diagnost и продолжает pipeline.
    Допустим только когда pipeline в статусе AWAITING_REPLY.

    Если уточнений достаточно — отправляет pipeline в фоновый воркер (202 Accepted).
    Если нужны ещё вопросы — возвращает новые вопросы синхронно (200 OK).
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Ответить на вопросы Diagnost",
        request=AgentReplyRequestSerializer,
        responses={
            status.HTTP_200_OK: OpenApiResponse(
                description="Нужны дополнительные уточнения. Ответьте на новые вопросы."
            ),
            status.HTTP_202_ACCEPTED: OpenApiResponse(
                description="Ответ принят, pipeline запущен в фоне. Опрашивайте /status/."
            ),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Pipeline не ожидает ответа."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Pipeline не найден."),
        },
    )
    def post(self, request: Request, pipeline_id: int) -> Response:
        try:
            pipeline = AgentPipeline.objects.get(pk=pipeline_id, created_by=request.user)
        except AgentPipeline.DoesNotExist:
            return Response(
                {"detail": "Pipeline не найден."}, status=status.HTTP_404_NOT_FOUND
            )

        if pipeline.status != AgentPipeline.Status.AWAITING_REPLY:
            return Response(
                {
                    "detail": (
                        f"Pipeline не ожидает ответа (текущий статус: {pipeline.status})."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        ser = AgentReplyRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user_reply = ser.validated_data["reply"]

        router = RouterService()
        try:
            result = router.reply(pipeline, user_reply=user_reply, user=request.user)
        except Exception as exc:
            _logger.exception("RouterService.reply failed for pipeline %s", pipeline.pk)
            pipeline.status = AgentPipeline.Status.FAILED
            pipeline.result = str(exc)
            pipeline.save(update_fields=["status", "result"])
            return Response(
                {
                    "pipeline_id": pipeline.pk,
                    "status": pipeline.status,
                    "detail": "Ошибка обработки ответа.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        if result["status"] == AgentPipeline.Status.AWAITING_REPLY:
            return Response(
                {
                    "pipeline_id": pipeline.pk,
                    "status": result["status"],
                    "message": result.get("message", ""),
                    "questions": result.get("questions", []),
                },
                status=status.HTTP_200_OK,
            )

        try:
            _dispatch_pipeline(pipeline)
        except Exception:
            _logger.error(
                "Failed to dispatch pipeline %s to broker.",
                pipeline.pk,
                exc_info=True,
            )
            pipeline.status = AgentPipeline.Status.FAILED
            pipeline.result = "Dispatch error — task could not be queued."
            pipeline.save(update_fields=["status", "result"])
            return Response(
                {
                    "pipeline_id": pipeline.pk,
                    "status": AgentPipeline.Status.FAILED,
                    "detail": "Не удалось поставить задачу в очередь. Попробуйте позже.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return Response(
            {
                "pipeline_id": pipeline.pk,
                "status": AgentPipeline.Status.RUNNING,
                "message": "Pipeline запущен в фоне. Используйте /status/ для отслеживания.",
            },
            status=status.HTTP_202_ACCEPTED,
        )


class AgentCancelView(APIView):
    """
    POST /api/v1/ai/agent/<pipeline_id>/cancel/

    Принудительно отменяет pipeline в статусе RUNNING или AWAITING_REPLY,
    переводя его в FAILED с сообщением «Отменено пользователем.»

    Нельзя отменить уже завершённый (COMPLETED/FAILED) pipeline — 409 Conflict.
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        operation_id="ai_agent_cancel",
        summary="Отменить выполнение pipeline",
        request=None,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Pipeline отменён."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Pipeline не найден."),
            status.HTTP_409_CONFLICT: OpenApiResponse(description="Pipeline уже завершён."),
        },
    )
    def post(self, request: Request, pipeline_id: int) -> Response:
        try:
            pipeline = AgentPipeline.objects.get(pk=pipeline_id, created_by=request.user)
        except AgentPipeline.DoesNotExist:
            return Response(
                {"detail": "Pipeline не найден."}, status=status.HTTP_404_NOT_FOUND
            )

        if pipeline.status in _TERMINAL_STATUSES:
            return Response(
                {"detail": "Pipeline уже завершён и не может быть отменён."},
                status=status.HTTP_409_CONFLICT,
            )

        pipeline.status = AgentPipeline.Status.FAILED
        pipeline.result = "Отменено пользователем."
        pipeline.save(update_fields=["status", "result", "updated_at"])
        _logger.info(
            "Pipeline %s cancelled by user %s", pipeline.pk, request.user.pk
        )
        return Response(
            {
                "detail": "Pipeline отменён.",
                "pipeline_id": pipeline.pk,
                "status": AgentPipeline.Status.FAILED,
            }
        )


class AgentResultView(APIView):
    """
    GET /api/v1/ai/agent/<pipeline_id>/result/

    Возвращает итоговый результат завершённого pipeline.
    Если pipeline ещё не завершён — 409 Conflict.
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Итоговый результат мультиагентного pipeline",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Результат pipeline."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Pipeline не найден."),
            status.HTTP_409_CONFLICT: OpenApiResponse(
                description="Pipeline ещё не завершён."
            ),
        },
    )
    def get(self, request: Request, pipeline_id: int) -> Response:
        try:
            pipeline = AgentPipeline.objects.get(pk=pipeline_id, created_by=request.user)
        except AgentPipeline.DoesNotExist:
            return Response(
                {"detail": "Pipeline не найден."}, status=status.HTTP_404_NOT_FOUND
            )

        if pipeline.status != AgentPipeline.Status.COMPLETED:
            return Response(
                {
                    "detail": (
                        f"Pipeline ещё не завершён (текущий статус: {pipeline.status})."
                    ),
                    "status": pipeline.status,
                },
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            {
                "pipeline_id": pipeline.pk,
                "status": pipeline.status,
                "result": pipeline.result,
                "task": pipeline.task,
                "completed_at": pipeline.updated_at,
            }
        )
