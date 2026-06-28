"""
Тесты фонового pipeline: диспетчеризация, статус-коды и retry-логика.

Покрытие (задача #278):
- POST /run/ → 202 + pipeline.status=RUNNING (DB), когда pipeline отправлен в фон
- POST /run/ → 200 + вопросы, когда статус AWAITING_REPLY
- POST /reply/ → 202 + фоновая диспетчеризация, когда аудитор возвращает ДОСТАТОЧНО
- run_pipeline_task: помечает pipeline FAILED после исчерпания max_retries
- Интеграционные тесты через реальный RouterService (только LLM-провайдер замокан)

Покрытие (задача #373 — silent broker failures):
- POST /run/ → 500, когда _dispatch_pipeline() бросает исключение
- POST /reply/ → 500, когда _dispatch_pipeline() бросает исключение
- POST /run/ → 202 + _dispatch_pipeline() вызван, когда диспетчер доступен
- POST /reply/ → 202 + _dispatch_pipeline() вызван, когда диспетчер доступен

Покрытие (задача #266 — background execution):
- _dispatch_pipeline использует threading.Thread при broker=memory://
- _dispatch_pipeline использует run_pipeline_task.delay при реальном брокере

Подход:
- _dispatch_pipeline замокана на уровне view, чтобы не требовать брокера/потока
- run_pipeline_task вызывается через .apply() для синхронного выполнения в тесте
- Интеграционные тесты используют patch(PATCH_PROVIDER) вместо patch(PATCH_ROUTER_START),
  чтобы проверить реальную логику переходов состояний в RouterService
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from celery.exceptions import MaxRetriesExceededError
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.models import AgentPipeline
from ai_assistant.providers.base import LLMResponse
from ai_assistant.tasks import run_pipeline_task

User = get_user_model()

pytestmark = pytest.mark.django_db

RUN_URL = "/api/v1/ai/agent/run/"

PATCH_DISPATCH = "ai_assistant.views_agents._dispatch_pipeline"
PATCH_ROUTER_START = "ai_assistant.agents.router.RouterService.start"
PATCH_ROUTER_REPLY = "ai_assistant.agents.router.RouterService.reply"
PATCH_EXECUTE = "ai_assistant.agents.router.RouterService._execute_pipeline"
PATCH_PROVIDER = "ai_assistant.agents.base.get_llm_provider"

PATCH_DELAY = "ai_assistant.tasks.run_pipeline_task.delay"
PATCH_APPLY = "ai_assistant.tasks.run_pipeline_task.apply"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_user(username: str) -> User:
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="pw",
    )


def _api_client(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _make_pipeline(
    user: User,
    task: str = "test task",
    pipeline_status: str = AgentPipeline.Status.PENDING,
) -> AgentPipeline:
    return AgentPipeline.objects.create(
        task=task,
        status=pipeline_status,
        created_by=user,
    )


# ---------------------------------------------------------------------------
# POST /run/ — background dispatch path (202)
# ---------------------------------------------------------------------------


class TestRunView202WhenDispatched:
    """POST /run/ должен возвращать 202, когда pipeline отправлен в фон."""

    def test_returns_202_when_router_dispatches(self):
        user = _make_user("run202_basic")
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.RUNNING,
            "message": "Pipeline запущен.",
            "questions": [],
        }

        with patch(PATCH_ROUTER_START, return_value=router_result), \
             patch(PATCH_DISPATCH):
            resp = client.post(RUN_URL, {"task": "do something"}, format="json")

        assert resp.status_code == status.HTTP_202_ACCEPTED

    def test_pipeline_status_is_running_in_response(self):
        user = _make_user("run202_status")
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.RUNNING,
            "message": "ok",
            "questions": [],
        }

        with patch(PATCH_ROUTER_START, return_value=router_result), \
             patch(PATCH_DISPATCH):
            resp = client.post(RUN_URL, {"task": "do something"}, format="json")

        data = resp.json()
        assert data["status"] == AgentPipeline.Status.RUNNING

    def test_dispatch_called_with_pipeline(self):
        """_dispatch_pipeline должен вызываться с созданным pipeline."""
        user = _make_user("run202_dispatch")
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.RUNNING,
            "message": "ok",
            "questions": [],
        }

        with patch(PATCH_ROUTER_START, return_value=router_result), \
             patch(PATCH_DISPATCH) as mock_dispatch:
            resp = client.post(RUN_URL, {"task": "do something"}, format="json")

        pipeline_id = resp.json()["pipeline_id"]
        mock_dispatch.assert_called_once()
        dispatched_pipeline = mock_dispatch.call_args[0][0]
        assert dispatched_pipeline.pk == pipeline_id

    def test_response_contains_pipeline_id_and_message(self):
        user = _make_user("run202_shape")
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.RUNNING,
            "message": "Pipeline запущен в фоне.",
            "questions": [],
        }

        with patch(PATCH_ROUTER_START, return_value=router_result), \
             patch(PATCH_DISPATCH):
            resp = client.post(RUN_URL, {"task": "something"}, format="json")

        data = resp.json()
        assert "pipeline_id" in data
        assert "message" in data


# ---------------------------------------------------------------------------
# POST /run/ — AWAITING_REPLY path (200 + questions)
# ---------------------------------------------------------------------------


class TestRunView200WhenAwaitingReply:
    """POST /run/ должен возвращать 200 + вопросы, когда статус AWAITING_REPLY."""

    def test_returns_200_with_questions(self):
        user = _make_user("run200_basic")
        client = _api_client(user)

        questions = ["What is the budget?", "What is the timeline?"]
        router_result = {
            "status": AgentPipeline.Status.AWAITING_REPLY,
            "message": "- What is the budget?\n- What is the timeline?",
            "questions": questions,
        }

        with patch(PATCH_ROUTER_START, return_value=router_result), \
             patch(PATCH_DISPATCH):
            resp = client.post(RUN_URL, {"task": "build something"}, format="json")

        assert resp.status_code == status.HTTP_200_OK

    def test_response_contains_questions_list(self):
        user = _make_user("run200_questions")
        client = _api_client(user)

        questions = ["What is the budget?", "What is the timeline?"]
        router_result = {
            "status": AgentPipeline.Status.AWAITING_REPLY,
            "message": "Please clarify",
            "questions": questions,
        }

        with patch(PATCH_ROUTER_START, return_value=router_result), \
             patch(PATCH_DISPATCH):
            resp = client.post(RUN_URL, {"task": "build something"}, format="json")

        data = resp.json()
        assert data["status"] == AgentPipeline.Status.AWAITING_REPLY
        assert data["questions"] == questions

    def test_dispatch_not_called_when_awaiting_reply(self):
        """Фоновая диспетчеризация не должна вызываться, пока идёт уточнение."""
        user = _make_user("run200_nodispatch")
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.AWAITING_REPLY,
            "message": "Need more info",
            "questions": ["Q?"],
        }

        with patch(PATCH_ROUTER_START, return_value=router_result), \
             patch(PATCH_DISPATCH) as mock_dispatch:
            client.post(RUN_URL, {"task": "do something"}, format="json")

        mock_dispatch.assert_not_called()

    def test_response_contains_pipeline_id_and_message(self):
        user = _make_user("run200_shape")
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.AWAITING_REPLY,
            "message": "Clarification needed",
            "questions": ["Q?"],
        }

        with patch(PATCH_ROUTER_START, return_value=router_result), \
             patch(PATCH_DISPATCH):
            resp = client.post(RUN_URL, {"task": "something"}, format="json")

        data = resp.json()
        assert "pipeline_id" in data
        assert "message" in data
        assert "questions" in data


# ---------------------------------------------------------------------------
# POST /reply/ — background dispatch after ДОСТАТОЧНО (202)
# ---------------------------------------------------------------------------


class TestReplyView202WhenDispatched:
    """POST /reply/ должен вернуть 202 и запустить фоновое выполнение, когда аудитор говорит ДОСТАТОЧНО."""

    def _url(self, pipeline_id: int) -> str:
        return f"/api/v1/ai/agent/{pipeline_id}/reply/"

    def test_returns_202_after_auditor_sufficient(self):
        user = _make_user("reply202_basic")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.RUNNING,
            "message": "Pipeline готов к запуску.",
            "questions": [],
        }

        with patch(PATCH_ROUTER_REPLY, return_value=router_result), \
             patch(PATCH_DISPATCH):
            resp = client.post(self._url(pipeline.pk), {"reply": "good answer"}, format="json")

        assert resp.status_code == status.HTTP_202_ACCEPTED

    def test_dispatch_called_with_pipeline_on_sufficient(self):
        """_dispatch_pipeline должен вызываться с корректным pipeline."""
        user = _make_user("reply202_dispatch")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.RUNNING,
            "message": "ok",
            "questions": [],
        }

        with patch(PATCH_ROUTER_REPLY, return_value=router_result), \
             patch(PATCH_DISPATCH) as mock_dispatch:
            client.post(self._url(pipeline.pk), {"reply": "my answer"}, format="json")

        mock_dispatch.assert_called_once()
        dispatched_pipeline = mock_dispatch.call_args[0][0]
        assert dispatched_pipeline.pk == pipeline.pk

    def test_response_status_is_running(self):
        user = _make_user("reply202_status")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.RUNNING,
            "message": "ok",
            "questions": [],
        }

        with patch(PATCH_ROUTER_REPLY, return_value=router_result), \
             patch(PATCH_DISPATCH):
            resp = client.post(self._url(pipeline.pk), {"reply": "answer"}, format="json")

        data = resp.json()
        assert data["status"] == AgentPipeline.Status.RUNNING

    def test_dispatch_not_called_when_still_awaiting(self):
        """Диспетчеризация не вызывается, если аудитор всё ещё задаёт вопросы."""
        user = _make_user("reply202_nodispatch")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.AWAITING_REPLY,
            "message": "More questions",
            "questions": ["Q?"],
        }

        with patch(PATCH_ROUTER_REPLY, return_value=router_result), \
             patch(PATCH_DISPATCH) as mock_dispatch:
            client.post(self._url(pipeline.pk), {"reply": "vague"}, format="json")

        mock_dispatch.assert_not_called()


# ---------------------------------------------------------------------------
# run_pipeline_task — max retries exceeded → FAILED
# ---------------------------------------------------------------------------


class TestRunPipelineTaskRetryLogic:
    """run_pipeline_task должен пометить pipeline FAILED, когда исчерпаны попытки."""

    def test_pipeline_marked_failed_after_max_retries(self):
        user = _make_user("task_retry")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.RUNNING)

        exc = RuntimeError("transient error")

        with patch(PATCH_EXECUTE, side_effect=exc), \
             patch.object(
                 run_pipeline_task,
                 "retry",
                 side_effect=MaxRetriesExceededError(),
             ):
            run_pipeline_task.apply(args=[pipeline.pk])

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.FAILED

    def test_failed_result_contains_error_message(self):
        user = _make_user("task_retry_msg")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.RUNNING)

        exc = RuntimeError("db connection lost")

        with patch(PATCH_EXECUTE, side_effect=exc), \
             patch.object(
                 run_pipeline_task,
                 "retry",
                 side_effect=MaxRetriesExceededError(),
             ):
            run_pipeline_task.apply(args=[pipeline.pk])

        pipeline.refresh_from_db()
        assert pipeline.result is not None
        assert len(pipeline.result) > 0

    def test_already_completed_pipeline_not_overwritten(self):
        """Если pipeline уже COMPLETED, retry-обработчик не должен переписывать статус."""
        user = _make_user("task_retry_completed")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.COMPLETED)
        pipeline.result = "already done"
        pipeline.save()

        exc = RuntimeError("late error")

        with patch(PATCH_EXECUTE, side_effect=exc), \
             patch.object(
                 run_pipeline_task,
                 "retry",
                 side_effect=MaxRetriesExceededError(),
             ):
            run_pipeline_task.apply(args=[pipeline.pk])

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.COMPLETED
        assert pipeline.result == "already done"

    def test_nonexistent_pipeline_does_not_raise(self):
        """Если pipeline не найден, задача должна завершиться без исключений."""
        run_pipeline_task.apply(args=[999999])

    def test_pipeline_executed_on_success(self):
        """Когда _execute_pipeline не бросает исключение, task завершается нормально."""
        user = _make_user("task_ok")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.RUNNING)

        def _complete_pipeline(p: AgentPipeline) -> dict:
            p.status = AgentPipeline.Status.COMPLETED
            p.result = "done"
            p.save(update_fields=["status", "result"])
            return {"status": p.status}

        with patch(PATCH_EXECUTE, side_effect=_complete_pipeline):
            run_pipeline_task.apply(args=[pipeline.pk])

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.COMPLETED
        assert pipeline.result == "done"


# ---------------------------------------------------------------------------
# Integration: real RouterService transitions (only LLM provider mocked)
# ---------------------------------------------------------------------------


def _llm_mock(content: str = "result text with enough chars") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(
        content=content, tokens_input=5, tokens_output=5
    )
    return provider


class TestRunViewIntegration:
    """
    Интеграционные тесты: RouterService не мокается.
    Только LLM-провайдер замокан — реальный код Diagnost/Auditor исполняется.
    """

    def test_awaiting_reply_db_status_set_by_real_router(self):
        """
        Когда Diagnost возвращает вопросы, view должен сохранить AWAITING_REPLY в БД.
        Проверяется через реальный RouterService, а не мок.
        """
        user = _make_user("int_run_await")
        client = _api_client(user)

        with patch(PATCH_PROVIDER, return_value=_llm_mock("- What budget?\n- What timeline?")), \
             patch(PATCH_DISPATCH):
            resp = client.post(RUN_URL, {"task": "build something please"}, format="json")

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["status"] == AgentPipeline.Status.AWAITING_REPLY

        pipeline = AgentPipeline.objects.get(pk=data["pipeline_id"])
        assert pipeline.status == AgentPipeline.Status.AWAITING_REPLY

    def test_skip_clarify_task_dispatches_and_returns_202(self):
        """
        Задача с маркером 'без уточнений' пропускает Diagnost и сразу идёт в фон.
        RouterService не мокается — проверяется реальный путь skip-clarify.
        """
        user = _make_user("int_run_skip")
        client = _api_client(user)

        with patch(PATCH_PROVIDER, return_value=_llm_mock("long result with sufficient chars here")), \
             patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]), \
             patch(PATCH_DISPATCH) as mock_dispatch:
            resp = client.post(
                RUN_URL, {"task": "без уточнений сделай анализ"}, format="json"
            )

        assert resp.status_code == status.HTTP_202_ACCEPTED
        data = resp.json()
        assert data["status"] == AgentPipeline.Status.RUNNING
        mock_dispatch.assert_called_once()
        dispatched_pipeline = mock_dispatch.call_args[0][0]
        assert dispatched_pipeline.pk == data["pipeline_id"]

        pipeline = AgentPipeline.objects.get(pk=data["pipeline_id"])
        assert pipeline.status == AgentPipeline.Status.RUNNING

    def test_status_polling_returns_pipeline_with_steps(self):
        """
        GET /status/ должен возвращать pipeline и шаги после того, как Diagnost отработал.
        """
        user = _make_user("int_status_poll")
        client = _api_client(user)

        with patch(PATCH_PROVIDER, return_value=_llm_mock("- Q1?\n- Q2?")), \
             patch(PATCH_DISPATCH):
            run_resp = client.post(RUN_URL, {"task": "build something"}, format="json")

        pipeline_id = run_resp.json()["pipeline_id"]
        status_resp = client.get(f"/api/v1/ai/agent/{pipeline_id}/status/")

        assert status_resp.status_code == status.HTTP_200_OK
        data = status_resp.json()
        assert data["id"] == pipeline_id
        assert "status" in data
        assert isinstance(data["steps"], list)
        assert len(data["steps"]) >= 1


class TestReplyViewIntegration:
    """
    Интеграционные тесты /reply/: RouterService не мокается.
    """

    def _url(self, pipeline_id: int) -> str:
        return f"/api/v1/ai/agent/{pipeline_id}/reply/"

    def test_sufficient_reply_dispatches_background(self):
        """
        Когда аудитор отвечает ДОСТАТОЧНО, /reply/ должен вернуть 202 и запустить фон.
        Проверяется через реальный RouterService (только LLM замокан).
        """
        user = _make_user("int_reply_suff")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": [{"role": "assistant", "content": "Q?"}]}
        pipeline.save()
        client = _api_client(user)

        with patch(PATCH_PROVIDER, return_value=_llm_mock("ДОСТАТОЧНО")), \
             patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]), \
             patch(PATCH_DISPATCH) as mock_dispatch:
            resp = client.post(self._url(pipeline.pk), {"reply": "detailed answer"}, format="json")

        assert resp.status_code == status.HTTP_202_ACCEPTED
        mock_dispatch.assert_called_once()
        dispatched_pipeline = mock_dispatch.call_args[0][0]
        assert dispatched_pipeline.pk == pipeline.pk

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.RUNNING


# ---------------------------------------------------------------------------
# Dispatch failure: _dispatch_pipeline raises → view must return 500
# ---------------------------------------------------------------------------


class TestDispatchFailureSurfaces:
    """Сбой диспетчеризации (_dispatch_pipeline raises) должен возвращать 500."""

    _ROUTER_RUNNING = {
        "status": AgentPipeline.Status.RUNNING,
        "message": "ok",
        "questions": [],
    }

    def test_run_view_returns_500_when_dispatch_raises(self):
        """POST /run/ → 500 когда _dispatch_pipeline() бросает исключение."""
        user = _make_user("dispatch_fail_run")
        client = _api_client(user)

        with patch(PATCH_ROUTER_START, return_value=self._ROUTER_RUNNING), \
             patch(PATCH_DISPATCH, side_effect=Exception("broker unavailable")):
            resp = client.post(RUN_URL, {"task": "some task"}, format="json")

        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR

    def test_run_view_500_response_contains_detail(self):
        """POST /run/ 500-ответ должен содержать поле detail."""
        user = _make_user("dispatch_fail_run_detail")
        client = _api_client(user)

        with patch(PATCH_ROUTER_START, return_value=self._ROUTER_RUNNING), \
             patch(PATCH_DISPATCH, side_effect=Exception("broker unavailable")):
            resp = client.post(RUN_URL, {"task": "some task"}, format="json")

        assert "detail" in resp.json()

    def test_reply_view_returns_500_when_dispatch_raises(self):
        """POST /reply/ → 500 когда _dispatch_pipeline() бросает исключение."""
        user = _make_user("dispatch_fail_reply")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.RUNNING,
            "message": "ok",
            "questions": [],
        }

        with patch(PATCH_ROUTER_REPLY, return_value=router_result), \
             patch(PATCH_DISPATCH, side_effect=Exception("broker unavailable")):
            resp = client.post(
                f"/api/v1/ai/agent/{pipeline.pk}/reply/",
                {"reply": "my answer"},
                format="json",
            )

        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR

    def test_reply_view_500_response_contains_detail(self):
        """POST /reply/ 500-ответ должен содержать поле detail."""
        user = _make_user("dispatch_fail_reply_detail")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.RUNNING,
            "message": "ok",
            "questions": [],
        }

        with patch(PATCH_ROUTER_REPLY, return_value=router_result), \
             patch(PATCH_DISPATCH, side_effect=Exception("broker unavailable")):
            resp = client.post(
                f"/api/v1/ai/agent/{pipeline.pk}/reply/",
                {"reply": "my answer"},
                format="json",
            )

        assert "detail" in resp.json()

    def test_run_view_marks_pipeline_failed_when_dispatch_raises(self):
        """Dispatch failure при /run/ должен сохранить статус FAILED в БД."""
        user = _make_user("dispatch_fail_run_db")
        client = _api_client(user)

        with patch(PATCH_ROUTER_START, return_value=self._ROUTER_RUNNING), \
             patch(PATCH_DISPATCH, side_effect=Exception("broker unavailable")):
            resp = client.post(RUN_URL, {"task": "some task"}, format="json")

        pipeline_id = resp.json()["pipeline_id"]
        pipeline = AgentPipeline.objects.get(pk=pipeline_id)
        assert pipeline.status == AgentPipeline.Status.FAILED

    def test_reply_view_marks_pipeline_failed_when_dispatch_raises(self):
        """Dispatch failure при /reply/ должен сохранить статус FAILED в БД."""
        user = _make_user("dispatch_fail_reply_db")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()
        client = _api_client(user)

        router_result = {
            "status": AgentPipeline.Status.RUNNING,
            "message": "ok",
            "questions": [],
        }

        with patch(PATCH_ROUTER_REPLY, return_value=router_result), \
             patch(PATCH_DISPATCH, side_effect=Exception("broker unavailable")):
            client.post(
                f"/api/v1/ai/agent/{pipeline.pk}/reply/",
                {"reply": "my answer"},
                format="json",
            )

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.FAILED


# ---------------------------------------------------------------------------
# _dispatch_pipeline unit tests: thread vs Celery routing
# ---------------------------------------------------------------------------


class TestDispatchPipelineRouting:
    """_dispatch_pipeline должен использовать threading при memory://, Celery иначе."""

    def test_memory_broker_uses_thread(self):
        """При broker=memory:// dispatch запускает daemon-поток."""
        import threading

        from django.test import override_settings

        from ai_assistant.views_agents import _dispatch_pipeline

        user = _make_user("dp_thread")
        pipeline = _make_pipeline(user)

        started_threads: list[threading.Thread] = []

        def _capture_start(self: threading.Thread) -> None:
            started_threads.append(self)

        with override_settings(CELERY_BROKER_URL="memory://"), \
             patch(PATCH_EXECUTE), \
             patch.object(threading.Thread, "start", _capture_start):
            _dispatch_pipeline(pipeline)

        assert len(started_threads) == 1
        t = started_threads[0]
        assert t.daemon is True
        assert f"pipeline-{pipeline.pk}" in t.name

    def test_redis_broker_uses_celery_delay(self):
        """При broker=redis:// dispatch вызывает run_pipeline_task.delay()."""
        from django.test import override_settings

        from ai_assistant.views_agents import _dispatch_pipeline

        user = _make_user("dp_redis")
        pipeline = _make_pipeline(user)

        with override_settings(CELERY_BROKER_URL="redis://redis:6379/0"), \
             patch(PATCH_DELAY) as mock_delay:
            _dispatch_pipeline(pipeline)

        mock_delay.assert_called_once_with(pipeline.pk)


# ---------------------------------------------------------------------------
# _run_pipeline_in_thread unit tests: error handling
# ---------------------------------------------------------------------------


class TestRunPipelineInThread:
    """_run_pipeline_in_thread должна корректно обрабатывать ошибки."""

    def test_thread_marks_pipeline_failed_on_exception(self):
        """При исключении в _execute_pipeline поток помечает pipeline FAILED."""
        from ai_assistant.views_agents import _run_pipeline_in_thread

        user = _make_user("thread_fail")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.RUNNING)

        with patch(PATCH_EXECUTE, side_effect=RuntimeError("agent crash")):
            _run_pipeline_in_thread(pipeline.pk)

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.FAILED
        assert pipeline.result is not None

    def test_thread_skips_nonexistent_pipeline(self):
        """Если pipeline не найден, поток завершается без исключений."""
        from ai_assistant.views_agents import _run_pipeline_in_thread

        _run_pipeline_in_thread(999999)

    def test_thread_does_not_overwrite_completed_pipeline(self):
        """Если pipeline уже COMPLETED, поток не переписывает статус."""
        from ai_assistant.views_agents import _run_pipeline_in_thread

        user = _make_user("thread_completed")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.COMPLETED)
        pipeline.result = "already done"
        pipeline.save()

        with patch(PATCH_EXECUTE, side_effect=RuntimeError("late error")):
            _run_pipeline_in_thread(pipeline.pk)

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.COMPLETED
        assert pipeline.result == "already done"


# ---------------------------------------------------------------------------
# GET /stream/ — SSE endpoint (task #291)
# ---------------------------------------------------------------------------


class TestAgentStreamViewAuth:
    """AgentStreamView — authentication via ?token= query parameter."""

    def test_missing_token_returns_401(self):
        """Request without ?token= gets HTTP 401 in the SSE error event."""
        from django.test import RequestFactory

        from ai_assistant.views_agents import AgentStreamView

        factory = RequestFactory()
        request = factory.get("/api/v1/ai/agent/1/stream/")
        response = AgentStreamView.as_view()(request, pipeline_id=1)
        assert response.status_code == 401

    def test_invalid_token_returns_401(self):
        """Garbage token string → 401."""
        from django.test import RequestFactory

        from ai_assistant.views_agents import AgentStreamView

        factory = RequestFactory()
        request = factory.get("/api/v1/ai/agent/1/stream/", {"token": "not.a.valid.jwt"})
        response = AgentStreamView.as_view()(request, pipeline_id=1)
        assert response.status_code == 401

    def test_error_response_content_type_is_event_stream(self):
        """Even error responses use text/event-stream content type."""
        from django.test import RequestFactory

        from ai_assistant.views_agents import AgentStreamView

        factory = RequestFactory()
        request = factory.get("/api/v1/ai/agent/1/stream/")
        response = AgentStreamView.as_view()(request, pipeline_id=1)
        assert "text/event-stream" in response["Content-Type"]


class TestAgentStreamViewAccess:
    """AgentStreamView — authorisation: pipeline ownership checks."""

    def _make_token(self, user: object) -> str:
        from rest_framework_simplejwt.tokens import AccessToken

        return str(AccessToken.for_user(user))  # type: ignore[arg-type]

    def test_valid_token_nonexistent_pipeline_returns_404(self):
        """Valid JWT but pipeline_id does not exist → 404."""
        from django.test import RequestFactory

        from ai_assistant.views_agents import AgentStreamView

        user = _make_user("sse_404_user")
        token = self._make_token(user)

        factory = RequestFactory()
        request = factory.get(f"/api/v1/ai/agent/999999/stream/", {"token": token})
        response = AgentStreamView.as_view()(request, pipeline_id=999999)
        assert response.status_code == 404

    def test_valid_token_other_users_pipeline_returns_404(self):
        """Valid JWT but pipeline belongs to a different user → 404."""
        from django.test import RequestFactory

        from ai_assistant.views_agents import AgentStreamView

        owner = _make_user("sse_owner")
        requester = _make_user("sse_requester")
        pipeline = _make_pipeline(owner, pipeline_status=AgentPipeline.Status.RUNNING)
        token = self._make_token(requester)

        factory = RequestFactory()
        request = factory.get(
            f"/api/v1/ai/agent/{pipeline.pk}/stream/",
            {"token": token},
        )
        response = AgentStreamView.as_view()(request, pipeline_id=pipeline.pk)
        assert response.status_code == 404


class TestAgentStreamViewEventStream:
    """AgentStreamView — SSE event stream content and termination."""

    def _make_token(self, user: object) -> str:
        from rest_framework_simplejwt.tokens import AccessToken

        return str(AccessToken.for_user(user))  # type: ignore[arg-type]

    def test_returns_200_with_event_stream_content_type(self):
        """Valid token + owned pipeline → 200 with text/event-stream."""
        from unittest.mock import patch

        from django.test import RequestFactory

        from ai_assistant.views_agents import AgentStreamView

        user = _make_user("sse_200_user")
        pipeline = _make_pipeline(
            user, pipeline_status=AgentPipeline.Status.COMPLETED
        )
        token = self._make_token(user)

        factory = RequestFactory()
        request = factory.get(
            f"/api/v1/ai/agent/{pipeline.pk}/stream/",
            {"token": token},
        )
        # Mock _event_stream to avoid actual DB polling loop
        with patch.object(
            AgentStreamView,
            "_event_stream",
            return_value=iter(["data: {}\n\n"]),
        ):
            response = AgentStreamView.as_view()(request, pipeline_id=pipeline.pk)

        assert response.status_code == 200
        assert "text/event-stream" in response["Content-Type"]

    def test_stream_yields_pipeline_status_as_json(self):
        """Event stream data contains valid JSON with pipeline status."""
        import json

        from django.test import RequestFactory

        from ai_assistant.views_agents import AgentStreamView

        user = _make_user("sse_json_user")
        pipeline = _make_pipeline(
            user, pipeline_status=AgentPipeline.Status.COMPLETED
        )
        token = self._make_token(user)

        factory = RequestFactory()
        request = factory.get(
            f"/api/v1/ai/agent/{pipeline.pk}/stream/",
            {"token": token},
        )
        response = AgentStreamView.as_view()(request, pipeline_id=pipeline.pk)
        assert response.status_code == 200

        chunks = list(response.streaming_content)
        full_text = b"".join(chunks).decode()

        # At least one "data: " line should be present
        data_lines = [
            line for line in full_text.splitlines() if line.startswith("data: ")
        ]
        assert len(data_lines) >= 1

        # The first data line must be valid JSON with expected keys
        first_payload = json.loads(data_lines[0][len("data: "):])
        assert first_payload["id"] == pipeline.pk
        assert first_payload["status"] == AgentPipeline.Status.COMPLETED

    def test_stream_closes_after_completed_status(self):
        """Stream generator stops after emitting a COMPLETED event."""
        from django.test import RequestFactory

        from ai_assistant.views_agents import AgentStreamView

        user = _make_user("sse_close_user")
        pipeline = _make_pipeline(
            user, pipeline_status=AgentPipeline.Status.COMPLETED
        )
        token = self._make_token(user)

        factory = RequestFactory()
        request = factory.get(
            f"/api/v1/ai/agent/{pipeline.pk}/stream/",
            {"token": token},
        )
        response = AgentStreamView.as_view()(request, pipeline_id=pipeline.pk)
        chunks = list(response.streaming_content)
        full_text = b"".join(chunks).decode()

        # Must have exactly one data event (COMPLETED → stop immediately)
        data_lines = [
            line for line in full_text.splitlines() if line.startswith("data: ")
        ]
        assert len(data_lines) == 1, f"Expected 1 data event, got: {data_lines}"

    def test_stream_includes_cache_control_no_cache(self):
        """SSE response must carry Cache-Control: no-cache."""
        from unittest.mock import patch

        from django.test import RequestFactory

        from ai_assistant.views_agents import AgentStreamView

        user = _make_user("sse_cache_user")
        pipeline = _make_pipeline(
            user, pipeline_status=AgentPipeline.Status.COMPLETED
        )
        token = self._make_token(user)

        factory = RequestFactory()
        request = factory.get(
            f"/api/v1/ai/agent/{pipeline.pk}/stream/",
            {"token": token},
        )
        with patch.object(
            AgentStreamView,
            "_event_stream",
            return_value=iter(["data: {}\n\n"]),
        ):
            response = AgentStreamView.as_view()(request, pipeline_id=pipeline.pk)

        assert response["Cache-Control"] == "no-cache"

    def test_stream_closes_after_failed_status(self):
        """Stream generator also stops after emitting a FAILED event."""
        from django.test import RequestFactory

        from ai_assistant.views_agents import AgentStreamView

        user = _make_user("sse_failed_close")
        pipeline = _make_pipeline(
            user, pipeline_status=AgentPipeline.Status.FAILED
        )
        token = self._make_token(user)

        factory = RequestFactory()
        request = factory.get(
            f"/api/v1/ai/agent/{pipeline.pk}/stream/",
            {"token": token},
        )
        response = AgentStreamView.as_view()(request, pipeline_id=pipeline.pk)
        chunks = list(response.streaming_content)
        full_text = b"".join(chunks).decode()

        data_lines = [
            line for line in full_text.splitlines() if line.startswith("data: ")
        ]
        assert len(data_lines) == 1


# ---------------------------------------------------------------------------
# DELETE /api/v1/ai/agent/<id>/ — одиночное удаление
# ---------------------------------------------------------------------------


class TestAgentDeleteView:
    """DELETE /api/v1/ai/agent/<id>/ — удаление одной записи."""

    def _url(self, pipeline_id: int) -> str:
        return f"/api/v1/ai/agent/{pipeline_id}/"

    def test_delete_completed_pipeline_returns_204(self):
        user = _make_user("del_single_ok")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.COMPLETED)
        client = _api_client(user)

        resp = client.delete(self._url(pipeline.pk))

        assert resp.status_code == status.HTTP_204_NO_CONTENT

    def test_delete_removes_pipeline_from_db(self):
        user = _make_user("del_single_db")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.COMPLETED)
        client = _api_client(user)

        client.delete(self._url(pipeline.pk))

        assert not AgentPipeline.objects.filter(pk=pipeline.pk).exists()

    def test_delete_failed_pipeline_returns_204(self):
        user = _make_user("del_single_failed")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.FAILED)
        client = _api_client(user)

        resp = client.delete(self._url(pipeline.pk))

        assert resp.status_code == status.HTTP_204_NO_CONTENT

    def test_delete_pending_pipeline_returns_204(self):
        user = _make_user("del_single_pending")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.PENDING)
        client = _api_client(user)

        resp = client.delete(self._url(pipeline.pk))

        assert resp.status_code == status.HTTP_204_NO_CONTENT

    def test_delete_running_pipeline_returns_409(self):
        """Нельзя удалить pipeline в статусе RUNNING."""
        user = _make_user("del_single_running")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.RUNNING)
        client = _api_client(user)

        resp = client.delete(self._url(pipeline.pk))

        assert resp.status_code == status.HTTP_409_CONFLICT

    def test_delete_awaiting_reply_returns_204(self):
        """Pipeline в статусе AWAITING_REPLY можно удалить (пользователь отказывается отвечать)."""
        user = _make_user("del_single_await")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        client = _api_client(user)

        resp = client.delete(self._url(pipeline.pk))

        assert resp.status_code == status.HTTP_204_NO_CONTENT
        assert not AgentPipeline.objects.filter(pk=pipeline.pk).exists()

    def test_delete_running_does_not_remove_from_db(self):
        """Pipeline в статусе RUNNING остаётся в БД после попытки удаления."""
        user = _make_user("del_single_running_db")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.RUNNING)
        client = _api_client(user)

        client.delete(self._url(pipeline.pk))

        assert AgentPipeline.objects.filter(pk=pipeline.pk).exists()

    def test_delete_other_user_pipeline_returns_404(self):
        """Нельзя удалить pipeline другого пользователя."""
        owner = _make_user("del_owner")
        intruder = _make_user("del_intruder")
        pipeline = _make_pipeline(owner, pipeline_status=AgentPipeline.Status.COMPLETED)
        client = _api_client(intruder)

        resp = client.delete(self._url(pipeline.pk))

        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_delete_nonexistent_pipeline_returns_404(self):
        user = _make_user("del_single_404")
        client = _api_client(user)

        resp = client.delete(self._url(999999))

        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_delete_unauthenticated_returns_401(self):
        user = _make_user("del_single_anon")
        pipeline = _make_pipeline(user, pipeline_status=AgentPipeline.Status.COMPLETED)
        client = APIClient()

        resp = client.delete(self._url(pipeline.pk))

        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ---------------------------------------------------------------------------
# DELETE /api/v1/ai/agent/ — массовое удаление
# ---------------------------------------------------------------------------


class TestAgentBulkDeleteView:
    """DELETE /api/v1/ai/agent/ — удаление всей истории пользователя."""

    LIST_URL = "/api/v1/ai/agent/"

    def test_bulk_delete_removes_non_active_pipelines(self):
        user = _make_user("bulk_del_ok")
        _make_pipeline(user, pipeline_status=AgentPipeline.Status.COMPLETED)
        _make_pipeline(user, pipeline_status=AgentPipeline.Status.FAILED)
        _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        client = _api_client(user)

        resp = client.delete(self.LIST_URL)

        assert resp.status_code == status.HTTP_200_OK
        # Только RUNNING — по-настоящему недоступен для удаления.
        assert not AgentPipeline.objects.filter(created_by=user).exclude(
            status__in=[AgentPipeline.Status.RUNNING]
        ).exists()

    def test_bulk_delete_returns_deleted_count(self):
        user = _make_user("bulk_del_count")
        _make_pipeline(user, pipeline_status=AgentPipeline.Status.COMPLETED)
        _make_pipeline(user, pipeline_status=AgentPipeline.Status.FAILED)
        _make_pipeline(user, pipeline_status=AgentPipeline.Status.PENDING)
        client = _api_client(user)

        resp = client.delete(self.LIST_URL)

        assert resp.json()["deleted"] == 3

    def test_bulk_delete_preserves_running_pipelines(self):
        """Активные pipeline (RUNNING) не удаляются при bulk-delete."""
        user = _make_user("bulk_del_running")
        _make_pipeline(user, pipeline_status=AgentPipeline.Status.COMPLETED)
        running = _make_pipeline(user, pipeline_status=AgentPipeline.Status.RUNNING)
        client = _api_client(user)

        client.delete(self.LIST_URL)

        assert AgentPipeline.objects.filter(pk=running.pk).exists()

    def test_bulk_delete_removes_awaiting_reply_pipelines(self):
        """AWAITING_REPLY удаляется при bulk-delete — пользователь может отказаться отвечать."""
        user = _make_user("bulk_del_await")
        _make_pipeline(user, pipeline_status=AgentPipeline.Status.COMPLETED)
        awaiting = _make_pipeline(user, pipeline_status=AgentPipeline.Status.AWAITING_REPLY)
        client = _api_client(user)

        resp = client.delete(self.LIST_URL)

        assert resp.status_code == status.HTTP_200_OK
        assert not AgentPipeline.objects.filter(pk=awaiting.pk).exists()

    def test_bulk_delete_does_not_affect_other_users_pipelines(self):
        """Bulk-delete удаляет только записи текущего пользователя."""
        user = _make_user("bulk_del_isolation_me")
        other = _make_user("bulk_del_isolation_other")
        _make_pipeline(user, pipeline_status=AgentPipeline.Status.COMPLETED)
        other_pipeline = _make_pipeline(other, pipeline_status=AgentPipeline.Status.COMPLETED)
        client = _api_client(user)

        client.delete(self.LIST_URL)

        assert AgentPipeline.objects.filter(pk=other_pipeline.pk).exists()

    def test_bulk_delete_empty_history_returns_zero(self):
        """Если нечего удалять — возвращает deleted=0."""
        user = _make_user("bulk_del_empty")
        client = _api_client(user)

        resp = client.delete(self.LIST_URL)

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["deleted"] == 0

    def test_bulk_delete_unauthenticated_returns_401(self):
        client = APIClient()

        resp = client.delete(self.LIST_URL)

        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
