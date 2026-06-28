"""
RAG-ретривер: ищет наиболее релевантные чанки KB под запрос пользователя.

``retrieve(query, user, scope=None, top_k=None)``:
1. Считает эмбеддинг запроса через ``embedding_provider``.
2. Берёт queryset чанков, разрешённых пользователю
   (``visibility.visible_chunks_qs``); опционально сужает по ``scope``.
3. Сортирует по cosine-distance к запросу через pgvector.
4. Возвращает ``top_k`` чанков с расстоянием (метрика — cosine).

Каждый возвращённый чанк — ``RetrievedChunk(chunk, distance)``.
Чанки с distance > ``RAG_SCORE_THRESHOLD`` (cosine distance ∈ [0,2])
ниже порога качества — отбрасываются.

Исключение ``EmbeddingDimensionMismatchError`` выбрасывается, если pgvector
обнаруживает несоответствие размерностей вектора и столбца таблицы (например,
после изменения ``EMBEDDING_DIM`` без полного переиндексирования). Это позволяет
вызывающему коду (views) вернуть информативный 503 вместо 500.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.db import DataError

from pgvector.django import CosineDistance

from ai_assistant.models import KnowledgeChunk
from ai_assistant.providers.embeddings import get_embedding_provider
from ai_assistant.rag.visibility import visible_chunks_qs
from electronics_network.config import app_settings

_logger = logging.getLogger(__name__)


class EmbeddingDimensionMismatchError(Exception):
    """Размерность вектора запроса не совпадает с размерностью столбца в БД.

    Возникает при изменении ``EMBEDDING_DIM`` без выполнения
    ``manage.py migrate_embedding_dim``. База знаний временно недоступна
    для поиска; операции чтения/записи документов не затронуты.
    """


@dataclass(frozen=True)
class RetrievedChunk:
    """Чанк + дистанция (чем меньше — тем релевантнее)."""

    chunk: KnowledgeChunk
    distance: float


def retrieve(
    query: str,
    user: object | None,
    *,
    scope: str | None = None,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    """Топ-K чанков, релевантных запросу и видимых пользователем.

    Raises:
        EmbeddingDimensionMismatchError: если pgvector отклоняет запрос из-за
            несоответствия размерности вектора и столбца ``embedding``.
    """
    if not query or not query.strip():
        return []

    provider = get_embedding_provider()
    [vec] = provider.embed([query.strip()]).vectors

    qs = visible_chunks_qs(user)
    if scope:
        qs = qs.filter(document__scope=scope)

    k = top_k if top_k is not None else app_settings.rag_top_k
    threshold = app_settings.rag_score_threshold

    out: list[RetrievedChunk] = []
    try:
        annotated = (
            qs.annotate(distance=CosineDistance("embedding", vec))
            .order_by("distance")[: k * 2]  # запас под отсев по threshold
        )
        for chunk in annotated:
            d = float(chunk.distance)  # type: ignore[attr-defined]
            # cosine distance ∈ [0, 2]; чем меньше — тем ближе.  threshold —
            # максимально допустимая дистанция; при threshold==0 фильтр отключён.
            if threshold > 0 and d > threshold:
                continue
            out.append(RetrievedChunk(chunk=chunk, distance=d))
            if len(out) >= k:
                break
    except DataError as exc:
        msg = str(exc).lower()
        if "different vector dimensions" in msg or "wrong number of dimensions" in msg:
            _logger.warning(
                "RAG retrieval failed due to embedding dimension mismatch: %s. "
                "Run `manage.py migrate_embedding_dim` to fix.",
                exc,
            )
            raise EmbeddingDimensionMismatchError(
                "Размерность вектора запроса не совпадает с размерностью в БД. "
                "Выполните migrate_embedding_dim и повторите попытку."
            ) from exc
        raise
    return out
