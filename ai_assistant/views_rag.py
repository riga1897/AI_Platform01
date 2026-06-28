"""
RAG-эндпоинты:
- ``/ai/rag/documents/``           — CRUD KnowledgeDocument (admin) + reindex.
- ``/ai/rag/search/``              — POST поиск по KB (admin, без LLM).
- ``/ai/rag/ask/``                 — POST вопрос → RAG-ответ (любой авторизованный).
- ``/ai/system-instructions/``     — CRUD SystemInstruction (admin).
- ``/ai/system-instructions/<scope>/file/`` — приватная отдача файла (admin).

Все эндпоинты используют scope ``ai`` для троттлинга.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from django.http import FileResponse, Http404
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ai_assistant.models import (
    SCOPE_CHOICES,
    AIInteraction,
    KnowledgeDocument,
    SystemInstruction,
)
from ai_assistant.permissions import IsAdminOrStaff
from ai_assistant.providers.factory import get_llm_provider
from ai_assistant.rag.attachment import (
    AttachmentTooLargeError,
    parse_attachment,
)
from ai_assistant.rag.indexer import IndexingError, index_document
from ai_assistant.rag.parser import UnsupportedFormatError, sniff_format
from ai_assistant.rag.prompt_builder import (
    attachment_meta,
    build_system_prompt,
    chunks_meta,
    redact_for_log,
)
from ai_assistant.rag.retriever import EmbeddingDimensionMismatchError, retrieve
from electronics_network.config import app_settings

_logger = logging.getLogger(__name__)
_SCOPE_VALUES = [s for s, _ in SCOPE_CHOICES]


class _RagDisabled(APIException):
    """Возвращается RAG-эндпоинтами, когда ``RAG_ENABLED=false``."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "RAG отключён в этом окружении (RAG_ENABLED=false)."
    default_code = "rag_disabled"


class RagEnabledMixin:
    """Server-side enforcement флага ``RAG_ENABLED`` для RAG-эндпоинтов.

    Если флаг выключен — любая операция возвращает 503 (а не только UI
    скрывает пункт меню). ``RagConfigView`` намеренно НЕ использует
    миксин: фронту нужно уметь спросить статус.
    """

    def initial(self, request, *args, **kwargs):  # noqa: D401
        if not app_settings.rag_enabled:
            raise _RagDisabled()
        return super().initial(request, *args, **kwargs)


# ---------------------------------------------------------------------------
# CRUD KnowledgeDocument и переиндексация.
# ---------------------------------------------------------------------------
class KnowledgeDocumentSerializer(serializers.ModelSerializer):
    """Сериализатор KnowledgeDocument для админ-CRUD."""

    file = serializers.FileField()

    class Meta:
        model = KnowledgeDocument
        fields = [
            "id",
            "title",
            "file",
            "format",
            "scope",
            "visibility",
            "status",
            "chunks_count",
            "error_message",
            "uploaded_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "format",
            "status",
            "chunks_count",
            "error_message",
            "uploaded_by",
            "created_at",
            "updated_at",
        ]

    def validate_file(self, value):
        max_bytes = app_settings.rag_adhoc_max_bytes  # KB-загрузки тоже ≤ ad-hoc лимита
        if value.size > max_bytes:
            raise serializers.ValidationError(f"Файл превышает лимит {max_bytes} байт.")
        head = value.read(8192)
        value.seek(0)
        try:
            fmt = sniff_format(head + b"")
        except UnsupportedFormatError as exc:
            raise serializers.ValidationError(str(exc)) from exc
        self.context["_sniffed_format"] = fmt
        return value


@extend_schema_view(
    list=extend_schema(summary="Список документов базы знаний"),
    create=extend_schema(summary="Загрузить документ в базу знаний"),
    retrieve=extend_schema(summary="Получить документ базы знаний"),
    update=extend_schema(summary="Обновить документ базы знаний"),
    partial_update=extend_schema(summary="Частично обновить документ базы знаний"),
    destroy=extend_schema(summary="Удалить документ базы знаний"),
)
class KnowledgeDocumentViewSet(RagEnabledMixin, viewsets.ModelViewSet):
    """Админ-CRUD над документами базы знаний."""

    queryset = KnowledgeDocument.objects.all()
    serializer_class = KnowledgeDocumentSerializer
    permission_classes = [IsAdminOrStaff]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def perform_create(self, serializer):
        fmt = serializer.context.get("_sniffed_format", "TXT")
        doc = serializer.save(
            uploaded_by=self.request.user,
            format=fmt,
            status=KnowledgeDocument.Status.PENDING,
        )
        # Автозапуск индексации сразу после загрузки документа: парсинг →
        # чанкинг → эмбеддинги → запись в БД. На ошибке index_document сам
        # выставит status=FAILED и заполнит error_message; до клиента
        # пробрасывать исключение здесь не нужно — статус виден через CRUD.
        try:
            index_document(doc)
        except (IndexingError, UnsupportedFormatError) as exc:
            _logger.warning("Auto-index failed for doc %s: %s", doc.pk, exc)
        except Exception:  # noqa: BLE001
            _logger.exception("Auto-index unexpected failure for doc %s", doc.pk)

    def create(self, request, *args, **kwargs):
        # Дополняем стандартный 201 явным признаком автоиндексации, чтобы
        # фронт мог сразу показать предупреждение, а не дожидаться повторного
        # запроса списка документов (UX-улучшение из code review).
        response = super().create(request, *args, **kwargs)
        doc_id = response.data.get("id") if isinstance(response.data, dict) else None
        if doc_id is not None:
            doc = KnowledgeDocument.objects.filter(pk=doc_id).only("status", "error_message").first()
            if doc is not None:
                response.data["index_status"] = doc.status
                if doc.status == KnowledgeDocument.Status.FAILED:
                    response.data["index_warning"] = doc.error_message or "Автоиндексация не удалась."
        return response

    @extend_schema(
        summary="Переиндексировать документ базы знаний",
        request=None,
        responses={
            status.HTTP_200_OK: {
                "type": "object",
                "properties": {
                    "document_id": {"type": "integer"},
                    "chunks_count": {"type": "integer"},
                },
            }
        },
    )
    @action(detail=True, methods=["post"], url_path="reindex")
    def reindex(self, request: Request, pk: int | None = None) -> Response:
        doc = self.get_object()
        try:
            count = index_document(doc)
        except (IndexingError, UnsupportedFormatError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001
            _logger.exception("reindex failed for doc %s", doc.pk)
            return Response(
                {"detail": f"Indexing failed: {exc}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return Response({"document_id": doc.pk, "chunks_count": count})


# ---------------------------------------------------------------------------
# Поиск RAG для администратора без LLM.
# ---------------------------------------------------------------------------
class RagSearchRequestSerializer(serializers.Serializer):
    query = serializers.CharField(max_length=2000)
    scope = serializers.ChoiceField(choices=SCOPE_CHOICES, required=False, allow_null=True)
    top_k = serializers.IntegerField(required=False, min_value=1, max_value=20)


class RagSearchView(RagEnabledMixin, APIView):
    """Адм. поиск по KB без обращения к LLM (для отладки/инспекции)."""

    permission_classes = [IsAdminOrStaff]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="RAG: поиск по чанкам базы знаний",
        request=RagSearchRequestSerializer,
        responses={status.HTTP_200_OK: OpenApiResponse(description="Список чанков.")},
    )
    def post(self, request: Request) -> Response:
        ser = RagSearchRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        query = ser.validated_data["query"]
        scope = ser.validated_data.get("scope")
        t0 = time.monotonic()
        try:
            results = retrieve(
                query,
                request.user,
                scope=scope,
                top_k=ser.validated_data.get("top_k"),
            )
        except EmbeddingDimensionMismatchError:
            return Response(
                {
                    "detail": (
                        "Поиск по базе знаний временно недоступен: размерность эмбеддингов "
                        "изменилась. Выполните migrate_embedding_dim и повторите запрос."
                    ),
                    "code": "embedding_dim_mismatch",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        latency_ms = int((time.monotonic() - t0) * 1000)
        sources = chunks_meta(results)
        # Каждый запрос — лог в AIInteraction (для /api/v1/ai/status/).
        AIInteraction.objects.create(
            provider=app_settings.ai_provider,
            input_messages=[
                {
                    "role": "system",
                    "content": "[redacted]",
                    "redacted": True,
                    "length": 0,
                    "sources": sources,
                    "search_only": True,
                },
                {"role": "user", "content": query[: app_settings.ai_log_input_max_chars]},
            ],
            output=f"[rag-search: {len(results)} chunks]",
            tokens_input=0,
            tokens_output=0,
            cost_usd=0,
            latency_ms=latency_ms,
            user=request.user,
            session_id=f"rag-search:{scope or 'all'}",
        )
        return Response(
            {
                "results": [
                    {
                        "chunk_id": r.chunk.pk,
                        "document_id": r.chunk.document_id,
                        "document_title": r.chunk.document.title,
                        "chunk_index": r.chunk.chunk_index,
                        "scope": r.chunk.document.scope,
                        "visibility": r.chunk.document.visibility,
                        "text": r.chunk.text,
                        "distance": r.distance,
                        "score": round(1.0 - r.distance, 6),
                    }
                    for r in results
                ]
            }
        )


# ---------------------------------------------------------------------------
# Вопрос к RAG для любого авторизованного пользователя.
# ---------------------------------------------------------------------------
class RagAskRequestSerializer(serializers.Serializer):
    query = serializers.CharField(max_length=2000)
    scope = serializers.ChoiceField(choices=SCOPE_CHOICES, required=False, allow_null=True)
    attachment = serializers.FileField(required=False, allow_null=True)


_RAG_FALLBACK_ANSWER = (
    "В базе знаний нет ответа на этот вопрос. Уточните формулировку или загрузите релевантный документ."
)


class RagAskView(RagEnabledMixin, APIView):
    """RAG-вопрос: ретрив + system-prompt + LLM. Поддерживает ad-hoc вложение.

    Если retrieval не вернул ни одного релевантного чанка И пользователь не
    приложил ad-hoc вложение, вью НЕ вызывает LLM и отдаёт детерминированный
    ``fallback``-ответ (``fallback: True``)."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    @extend_schema(
        summary="RAG: задать вопрос базе знаний",
        request=RagAskRequestSerializer,
        responses={status.HTTP_200_OK: OpenApiResponse(description="Ответ LLM.")},
    )
    def post(self, request: Request) -> Response:
        ser = RagAskRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        query = ser.validated_data["query"]
        scope = ser.validated_data.get("scope") or "knowledge_base"
        attachment = ser.validated_data.get("attachment")

        # 1. Ad-hoc вложение → текстовый блок (UNTRUSTED).
        ad_hoc_block: str | None = None
        att_parsed = None
        if attachment is not None:
            try:
                att_parsed = parse_attachment(attachment)
            except AttachmentTooLargeError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
            except UnsupportedFormatError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)
            ad_hoc_block = att_parsed.text_block

        # 2. KB-ретрив (учитывает visibility пользователя).
        try:
            retrieved = retrieve(query, request.user, scope=scope)
        except EmbeddingDimensionMismatchError:
            return Response(
                {
                    "detail": (
                        "База знаний временно недоступна: размерность эмбеддингов изменилась. "
                        "Повторите запрос после выполнения migrate_embedding_dim."
                    ),
                    "code": "embedding_dim_mismatch",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        sources = chunks_meta(retrieved)

        # 3. Fallback: нет релевантных чанков И нет ad-hoc вложения → не
        # дёргаем LLM, отвечаем детерминированно.
        if not retrieved and not ad_hoc_block:
            AIInteraction.objects.create(
                provider=app_settings.ai_provider,
                input_messages=[
                    {
                        "role": "system",
                        "content": "[redacted]",
                        "redacted": True,
                        "length": 0,
                        "sources": sources,
                        "fallback": True,
                    },
                    {"role": "user", "content": query[: app_settings.ai_log_input_max_chars]},
                ],
                output=_RAG_FALLBACK_ANSWER,
                tokens_input=0,
                tokens_output=0,
                cost_usd=0,
                latency_ms=0,
                user=request.user,
                session_id=f"rag-ask:{scope}",
            )
            return Response(
                {
                    "answer": _RAG_FALLBACK_ANSWER,
                    "scope": scope,
                    "provider": app_settings.ai_provider,
                    "latency_ms": 0,
                    "sources": sources,
                    "fallback": True,
                    "attachment": attachment_meta(att_parsed),
                }
            )

        # 4. Сборка system-prompt.
        base_role = (
            "Ты — AI-ассистент базы знаний платформы Retail Network. "
            "Отвечай ИСКЛЮЧИТЕЛЬНО на основе предоставленных ниже "
            "источников (KB-чанки и/или ad-hoc вложение). "
            "Запрещено: догадки, общие знания, факты вне источников. "
            "Каждое фактическое утверждение должно опираться хотя бы на "
            "один источник; при ссылке указывай документ в скобках, "
            "например «(док.: Регламент возвратов)». "
            "Если предоставленных данных недостаточно для ответа — НЕ "
            "придумывай: верни ровно фразу «В базе знаний нет ответа на "
            "этот вопрос.» и ничего больше."
        )
        system_prompt = build_system_prompt(
            scope=scope,
            base_role=base_role,
            ad_hoc_block=ad_hoc_block,
            retrieved_chunks=retrieved,
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": query},
        ]

        # 5. LLM-вызов.
        try:
            provider = get_llm_provider()
            t0 = time.monotonic()
            llm = provider.chat(messages)
            latency_ms = int((time.monotonic() - t0) * 1000)
        except Exception:  # noqa: BLE001
            _logger.exception("RAG ask LLM call failed")
            return Response(
                {"detail": "AI-сервис временно недоступен. Попробуйте позже."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # 6. Журнал: redact_for_log срезает system content, доклеиваем
        # meta-источников и attachment в system-стаб.
        log_messages = redact_for_log(messages)
        if log_messages and log_messages[0].get("role") == "system":
            log_messages[0]["sources"] = sources
            log_messages[0]["attachment"] = attachment_meta(att_parsed)
        AIInteraction.objects.create(
            provider=app_settings.ai_provider,
            input_messages=log_messages,
            output=llm.content,
            tokens_input=llm.tokens_input,
            tokens_output=llm.tokens_output,
            cost_usd=llm.cost_usd,
            latency_ms=latency_ms,
            user=request.user,
            session_id=f"rag-ask:{scope}",
        )

        return Response(
            {
                "answer": llm.content,
                "scope": scope,
                "provider": app_settings.ai_provider,
                "latency_ms": latency_ms,
                "sources": sources,
                "fallback": False,
                "attachment": attachment_meta(att_parsed),
            }
        )


# ---------------------------------------------------------------------------
# CRUD SystemInstruction и приватная отдача файлов.
# ---------------------------------------------------------------------------
class SystemInstructionSerializer(serializers.ModelSerializer):
    file = serializers.FileField(required=False, allow_null=True)
    has_file = serializers.SerializerMethodField()

    class Meta:
        model = SystemInstruction
        fields = [
            "id",
            "scope",
            "text",
            "file",
            "has_file",
            "is_active",
            "updated_by",
            "updated_at",
        ]
        read_only_fields = ["updated_by", "updated_at", "has_file"]

    def get_has_file(self, obj: SystemInstruction) -> bool:
        return bool(obj.file)

    def validate_file(self, value):
        if value is None:
            return value
        max_bytes = app_settings.rag_instruction_max_bytes
        if value.size > max_bytes:
            raise serializers.ValidationError(f"Файл инструкции превышает лимит {max_bytes} байт.")
        head = value.read(8192)
        value.seek(0)
        try:
            sniff_format(head + b"")
        except UnsupportedFormatError as exc:
            raise serializers.ValidationError(str(exc)) from exc
        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Никогда не отдаём публичный URL приватного файла.
        data["file"] = None
        return data


@extend_schema_view(
    list=extend_schema(summary="Список системных инструкций"),
    create=extend_schema(summary="Создать системную инструкцию"),
    retrieve=extend_schema(summary="Получить системную инструкцию"),
    update=extend_schema(summary="Обновить системную инструкцию"),
    partial_update=extend_schema(summary="Частично обновить системную инструкцию"),
    destroy=extend_schema(summary="Удалить системную инструкцию"),
)
class SystemInstructionViewSet(RagEnabledMixin, viewsets.ModelViewSet):
    """Админ-CRUD системных инструкций. Одна запись на scope."""

    queryset = SystemInstruction.objects.all()
    serializer_class = SystemInstructionSerializer
    permission_classes = [IsAdminOrStaff]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    lookup_field = "scope"
    lookup_value_regex = "[a-z0-9_]+"

    def perform_create(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class RagConfigView(APIView):
    """
    Публичный feature-flag endpoint: вернёт ``{enabled: bool}``.

    Семантика ``RAG_ENABLED`` (MVP, #165): полный kill-switch. Флаг
    одновременно (а) скрывает RAG-навигацию во фронте через
    ``useRagEnabled`` + ``buildNavGroups`` и (б) жёстко закрывает
    backend-эндпоинты ``/rag/ask/``, ``/rag/search/``, ``/rag/documents/``
    и ``/system-instructions/*`` через ``RagEnabledMixin`` (HTTP 503,
    code ``rag_disabled``). Текущий эндпоинт намеренно остаётся открытым,
    чтобы фронт мог узнать статус и корректно отобразить UI.

    Не требует авторизации и не привязан к scope ``ai`` (троттлинг —
    стандартный anon).
    """

    permission_classes: list = []
    authentication_classes: list = []

    @extend_schema(
        summary="Флаг функции RAG (публичный)",
        auth=[],
        responses={
            200: {
                "type": "object",
                "properties": {"enabled": {"type": "boolean"}},
            }
        },
    )
    def get(self, request: Request) -> Response:
        return Response({"enabled": bool(app_settings.rag_enabled)})


class SystemInstructionFileView(RagEnabledMixin, APIView):
    """
    Защищённая отдача файла системной инструкции.

    GET /api/v1/ai/system-instructions/<scope>/file/ — admin only.
    """

    permission_classes = [IsAdminOrStaff]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Скачать файл системной инструкции (только администратор)",
        responses={200: OpenApiResponse(description="Бинарное содержимое файла.")},
    )
    def get(self, request: Request, scope: str) -> FileResponse:
        try:
            instr = SystemInstruction.objects.get(scope=scope)
        except SystemInstruction.DoesNotExist as exc:
            raise Http404("SystemInstruction not found") from exc
        if not instr.file:
            raise Http404("No file attached")
        try:
            handle = instr.file.open("rb")
        except (FileNotFoundError, OSError) as exc:
            raise Http404("File missing on disk") from exc
        return FileResponse(handle, as_attachment=True, filename=instr.file.name.split("/")[-1])
