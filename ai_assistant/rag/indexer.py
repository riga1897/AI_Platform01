"""
Идемпотентная индексация ``KnowledgeDocument`` в ``KnowledgeChunk`` с
эмбеддингами через провайдера.

``index_document(document)``:
1. Удаляет все старые ``KnowledgeChunk`` документа.
2. Извлекает текст файла (``parser.extract_text``).
3. Режет текст на чанки (``chunker.chunk_text``) по настройкам RAG.
4. Каждый чанк пропускается через ``sanitize_external_text``.
5. Считает эмбеддинги через ``get_embedding_provider().embed_batch``.
6. Создаёт ``KnowledgeChunk`` строки в bulk.
7. Обновляет ``status`` и ``chunks_count`` документа; на ошибку — ``FAILED``.

Идемпотентность: повторный вызов даёт тот же результат (старые чанки
сносятся в начале).
"""

from __future__ import annotations

import logging

from django.db import transaction

from ai_assistant.models import KnowledgeChunk, KnowledgeDocument
from ai_assistant.providers.embeddings import get_embedding_provider
from ai_assistant.rag.chunker import chunk_text
from ai_assistant.rag.parser import extract_text
from ai_assistant.rag.sanitize import sanitize_external_text
from electronics_network.config import app_settings

_logger = logging.getLogger(__name__)


class IndexingError(RuntimeError):
    """Не удалось проиндексировать документ (см. сообщение)."""


def index_document(document: KnowledgeDocument) -> int:
    """
    Проиндексировать ``document``. Возвращает количество созданных чанков.

    На любой ошибке статус документа становится ``FAILED``, ``error_message``
    содержит детали; исключение пробрасывается наверх.
    """
    document.status = KnowledgeDocument.Status.INDEXING
    document.error_message = ""
    document.save(update_fields=["status", "error_message", "updated_at"])

    try:
        with document.file.open("rb") as fh:
            data = fh.read()

        text = extract_text(data)
        if not text.strip():
            raise IndexingError("Документ пуст или не содержит извлекаемого текста.")

        pieces = chunk_text(
            text,
            size=app_settings.rag_chunk_size,
            overlap=app_settings.rag_chunk_overlap,
        )
        # Санитизация чанков (на случай, если PDF содержит chat-template маркеры).
        pieces = [sanitize_external_text(p) for p in pieces]
        pieces = [p for p in pieces if p.strip()]
        if not pieces:
            raise IndexingError("После чанкования не осталось текста.")

        provider = get_embedding_provider()
        # Батчим вызовы эмбеддингов, чтобы не упереться в лимит payload/
        # токенов провайдера на больших документах. batch=0 → один вызов.
        batch = int(getattr(app_settings, "rag_embed_batch_size", 0) or 0)
        embeddings: list = []
        if batch <= 0 or batch >= len(pieces):
            embeddings = list(provider.embed(pieces).vectors)
        else:
            for start in range(0, len(pieces), batch):
                part = pieces[start : start + batch]
                embeddings.extend(provider.embed(part).vectors)
        if len(embeddings) != len(pieces):
            raise IndexingError(
                f"Провайдер эмбеддингов вернул {len(embeddings)} векторов "
                f"для {len(pieces)} чанков."
            )

        with transaction.atomic():
            KnowledgeChunk.objects.filter(document=document).delete()
            chunks = [
                KnowledgeChunk(
                    document=document,
                    chunk_index=i,
                    text=piece,
                    embedding=emb,
                    metadata={"len": len(piece)},
                )
                for i, (piece, emb) in enumerate(zip(pieces, embeddings))
            ]
            KnowledgeChunk.objects.bulk_create(chunks)

        document.status = KnowledgeDocument.Status.INDEXED
        document.chunks_count = len(pieces)
        document.error_message = ""
        document.save(
            update_fields=["status", "chunks_count", "error_message", "updated_at"]
        )
        return len(pieces)
    except Exception as exc:
        _logger.exception("Indexing failed for document %s", document.pk)
        document.status = KnowledgeDocument.Status.FAILED
        document.error_message = str(exc)[:1000]
        document.save(update_fields=["status", "error_message", "updated_at"])
        raise
