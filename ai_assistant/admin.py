"""Регистрация моделей ai_assistant в Django-админке."""

from django.contrib import admin, messages
from django.db.models import Count, Q
from django.utils.html import format_html

from ai_assistant.models import (
    AIInteraction,
    ChatMessageFeedback,
    ClassifierKeyword,
    KnowledgeChunk,
    KnowledgeDocument,
    SystemInstruction,
)
from ai_assistant.rag.indexer import IndexingError, index_document


@admin.register(AIInteraction)
class AIInteractionAdmin(admin.ModelAdmin):
    """Readonly-журнал AI-взаимодействий."""

    list_display = [
        "id", "provider", "user", "tokens_input", "tokens_output",
        "cost_usd", "latency_ms", "created_at",
    ]
    list_filter = ["provider", "created_at"]
    search_fields = ["user__username", "user__email", "session_id", "output"]
    readonly_fields = [
        "provider", "input_messages", "output", "tokens_input", "tokens_output",
        "cost_usd", "latency_ms", "user", "session_id", "created_at",
    ]

    def has_add_permission(self, request):  # type: ignore[override]
        return False

    def has_change_permission(self, request, obj=None):  # type: ignore[override]
        return False


@admin.register(KnowledgeDocument)
class KnowledgeDocumentAdmin(admin.ModelAdmin):
    """Управление документами базы знаний + bulk-reindex."""

    list_display = [
        "id", "title", "scope", "visibility", "format", "status",
        "chunks_count", "uploaded_by", "created_at",
    ]
    list_filter = ["status", "scope", "visibility", "format"]
    search_fields = ["title", "error_message"]
    readonly_fields = [
        "status", "chunks_count", "error_message",
        "uploaded_by", "created_at", "updated_at",
    ]
    actions = ["reindex_selected"]

    def save_model(self, request, obj, form, change):
        from ai_assistant.rag.parser import UnsupportedFormatError, sniff_format

        if not change:
            obj.uploaded_by = request.user
        # Авто-определение формата из содержимого файла (sniff): при
        # admin-загрузке поле format может быть пустым/неверным.
        try:
            obj.file.open("rb")
            head = obj.file.read(8192)
            obj.file.seek(0)
            obj.format = sniff_format(head)
        except (UnsupportedFormatError, OSError, ValueError) as exc:
            obj.status = KnowledgeDocument.Status.FAILED
            obj.error_message = f"Неподдерживаемый формат: {exc}"[:1000]
            super().save_model(request, obj, form, change)
            messages.error(request, f"Документ сохранён, но формат не распознан: {exc}")
            return
        super().save_model(request, obj, form, change)
        # Авто-индексация на admin-сохранение (parse → chunk → embed → store).
        try:
            count = index_document(obj)
            messages.success(request, f"Документ проиндексирован: чанков {count}")
        except (IndexingError, UnsupportedFormatError) as exc:
            messages.warning(request, f"Индексация не удалась: {exc}")
        except Exception as exc:  # noqa: BLE001
            messages.warning(request, f"Индексация прервана ошибкой: {exc}")

    @admin.action(description="Переиндексировать выбранные документы")
    def reindex_selected(self, request, queryset):
        ok = 0
        failed = 0
        for doc in queryset:
            try:
                index_document(doc)
                ok += 1
            except (IndexingError, Exception):  # noqa: BLE001
                failed += 1
        if ok:
            self.message_user(request, f"Проиндексировано: {ok}", messages.SUCCESS)
        if failed:
            self.message_user(request, f"Ошибок: {failed}", messages.WARNING)


@admin.register(KnowledgeChunk)
class KnowledgeChunkAdmin(admin.ModelAdmin):
    """Readonly-просмотр чанков (текст + meta)."""

    list_display = ["id", "document", "chunk_index", "created_at"]
    list_filter = ["document"]
    search_fields = ["text"]
    readonly_fields = ["document", "chunk_index", "text", "embedding", "metadata", "created_at"]

    def has_add_permission(self, request):  # type: ignore[override]
        return False

    def has_change_permission(self, request, obj=None):  # type: ignore[override]
        return False


@admin.register(SystemInstruction)
class SystemInstructionAdmin(admin.ModelAdmin):
    """Управление системными инструкциями (одна на scope)."""

    list_display = ["scope", "is_active", "updated_by", "updated_at"]
    list_filter = ["scope", "is_active"]
    readonly_fields = ["updated_by", "updated_at"]

    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(ClassifierKeyword)
class ClassifierKeywordAdmin(admin.ModelAdmin):
    """
    Управление ключевыми словами классификатора _classify_chat_message().

    Позволяет добавлять/отключать ключевые слова без деплоя.
    Изменения вступают в силу немедленно (считываются при каждом запросе).
    """

    list_display = ["keyword", "strength", "is_active", "created_by", "created_at"]
    list_filter = ["strength", "is_active"]
    search_fields = ["keyword"]
    readonly_fields = ["created_by", "created_at"]
    list_editable = ["is_active"]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(ChatMessageFeedback)
class ChatMessageFeedbackAdmin(admin.ModelAdmin):
    """
    Просмотр обратной связи пользователей на ответы AI-чата.

    Показывает агрегированную статистику мисклассификаций по контексту:
    — сколько пользователей получили неправильный тип ответа (pipeline vs быстрый).

    Мисклассификация = (was_complex != expected_pipeline) при наличии обоих значений.
    """

    list_display = [
        "id",
        "vote_badge",
        "context",
        "was_complex",
        "expected_pipeline",
        "misclassified_badge",
        "message_id",
        "created_at",
    ]
    list_filter = ["vote", "context", "was_complex", "expected_pipeline"]
    readonly_fields = [
        "message",
        "vote",
        "expected_pipeline",
        "context",
        "was_complex",
        "created_at",
    ]
    search_fields = ["context"]
    ordering = ["-created_at"]

    def has_add_permission(self, request):  # type: ignore[override]
        return False

    def has_change_permission(self, request, obj=None):  # type: ignore[override]
        return False

    @admin.display(description="Оценка")
    def vote_badge(self, obj):
        color = "#16a34a" if obj.vote == "up" else "#dc2626"
        icon = "👍" if obj.vote == "up" else "👎"
        return format_html('<span style="color:{}">{}</span>', color, icon)

    @admin.display(description="Мисклассификация", boolean=False)
    def misclassified_badge(self, obj):
        if obj.expected_pipeline is None or obj.was_complex is None:
            return format_html('<span style="color:#94a3b8">—</span>')
        if obj.was_complex != obj.expected_pipeline:
            return format_html('<span style="color:#dc2626;font-weight:bold">✗ Да</span>')
        return format_html('<span style="color:#16a34a">✓ Нет</span>')

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}

        qs = ChatMessageFeedback.objects.filter(
            expected_pipeline__isnull=False,
            was_complex__isnull=False,
        )

        stats_by_context = (
            qs.values("context")
            .annotate(
                total=Count("id"),
                misclassified=Count(
                    "id",
                    filter=Q(was_complex=True, expected_pipeline=False)
                    | Q(was_complex=False, expected_pipeline=True),
                ),
            )
            .order_by("context")
        )

        for row in stats_by_context:
            row["rate_pct"] = (
                round(row["misclassified"] / row["total"] * 100, 1) if row["total"] else 0.0
            )

        extra_context["misclassification_stats"] = list(stats_by_context)

        totals_qs = qs.aggregate(
            total=Count("id"),
            misclassified=Count(
                "id",
                filter=Q(was_complex=True, expected_pipeline=False)
                | Q(was_complex=False, expected_pipeline=True),
            ),
        )
        total = totals_qs["total"] or 0
        misclassified = totals_qs["misclassified"] or 0
        extra_context["overall_misclassification_rate"] = (
            round(misclassified / total * 100, 1) if total else 0.0
        )
        extra_context["overall_total"] = total
        extra_context["overall_misclassified"] = misclassified

        return super().changelist_view(request, extra_context=extra_context)
