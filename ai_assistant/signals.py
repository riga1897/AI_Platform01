"""
Django-сигналы приложения ai_assistant.

``refresh_product_embedding`` — post_save на Product:
обновляет ProductEmbedding при изменении text-полей товара.
Использует FakeEmbeddingProvider в dev (EMBEDDING_PROVIDER=fake),
не делает внешних HTTP-запросов.

``capture_document_file`` — pre_save на KnowledgeDocument:
запоминает текущее имя файла до сохранения, чтобы post_save-сигнал
мог определить, изменился ли файл документа.

``reindex_knowledge_document`` — post_save на KnowledgeDocument:
переиндексирует документ (пересчитывает чанки и эмбеддинги) если файл
был заменён. Пропускается при внутренних сохранениях indexer-а (те передают
``update_fields`` без ``file``).

Сигналы подключаются в ``AiAssistantConfig.ready()`` (apps.py).
"""

from __future__ import annotations

import logging

_logger = logging.getLogger(__name__)


def refresh_product_embedding(sender, instance, created: bool, **kwargs) -> None:
    """
    Обновить ProductEmbedding после сохранения товара.

    Пересчёт выполняется только если text-snapshot изменился
    (имя, бренд, модель, описание).  Это предотвращает лишние вызовы
    embedding-провайдера при незначительных правках (цена, сток и т.п.).
    """
    from ai_assistant.management.commands.build_embeddings import _product_text
    from ai_assistant.models import ProductEmbedding
    from ai_assistant.providers.embeddings import get_embedding_provider

    try:
        text = _product_text(instance)
        existing = ProductEmbedding.objects.filter(product=instance).first()
        if existing and existing.text_snapshot == text:
            return  # текст не изменился — пропускаем

        provider = get_embedding_provider()
        [vec] = provider.embed([text]).vectors
        ProductEmbedding.objects.update_or_create(
            product=instance,
            defaults={"embedding": vec, "text_snapshot": text},
        )
    except Exception:
        _logger.exception(
            "Failed to refresh ProductEmbedding for product_id=%s", instance.pk
        )


def capture_document_file(sender, instance, **kwargs) -> None:
    """
    pre_save: запомнить имя файла документа до сохранения.

    Сохраняет текущее значение поля ``file`` в атрибут ``_old_file``
    экземпляра. Если документ ещё не существует в БД — ``_old_file = None``.
    """
    if instance.pk is None:
        instance._old_file = None
        return
    try:
        old = sender.objects.filter(pk=instance.pk).values_list("file", flat=True).first()
        instance._old_file = old
    except Exception:
        instance._old_file = None


def reindex_knowledge_document(sender, instance, created: bool, **kwargs) -> None:
    """
    post_save: переиндексировать KnowledgeDocument при замене файла.

    Логика пропуска:
    - ``raw=True`` — загрузка фикстуры, не трогаем.
    - ``created=True`` — первичное создание обрабатывается отдельно
      (ingest_document / API-view вызывает index_document вручную).
    - ``update_fields`` не None и ``"file"`` не в нём — внутреннее сохранение
      из indexer.py (status, chunks_count и т.п.), пропускаем.
    - Файл не изменился (``_old_file == instance.file.name``) — пропускаем.

    При успехе обновляет статус документа через ``index_document``.
    Ошибки не пробрасываются — только логируются, чтобы не сломать сохранение.
    """
    if kwargs.get("raw"):
        return
    if created:
        return

    update_fields = kwargs.get("update_fields")
    if update_fields is not None and "file" not in update_fields:
        return

    explicit_file_save = update_fields is not None and "file" in update_fields

    old_file = getattr(instance, "_old_file", None)
    new_file = instance.file.name if instance.file else None
    if not explicit_file_save and old_file is not None and old_file == new_file:
        return

    try:
        from ai_assistant.tasks import reindex_document_task

        _logger.info(
            "File changed for KnowledgeDocument id=%s (%r → %r), dispatching async re-index.",
            instance.pk,
            old_file,
            new_file,
        )
        reindex_document_task.delay(instance.pk)
    except Exception:
        _logger.exception(
            "Failed to dispatch reindex task for KnowledgeDocument id=%s after file change",
            instance.pk,
        )
