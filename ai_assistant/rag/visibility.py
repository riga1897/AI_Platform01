"""
Фильтрация чанков базы знаний по правам пользователя.

``visible_chunks_qs(user)`` возвращает QuerySet ``KnowledgeChunk``,
который пользователь имеет право увидеть в RAG-ответе:

- Админ/staff видит чанки **любой** видимости.
- Обычный авторизованный пользователь видит только чанки документов
  с ``visibility=PUBLIC``.
- Чанки с ``visibility=STAFF_ONLY`` — никогда не возвращаются обычным
  пользователям, даже если их вопрос матчит лучше.

Это страхует от утечек внутренних KB-документов через ``rag/ask/``.
"""

from __future__ import annotations

from django.db.models import QuerySet

from ai_assistant.models import KnowledgeChunk, KnowledgeDocument
from electronics_network.docs_auth import _is_admin


def visible_chunks_qs(user: object | None) -> QuerySet[KnowledgeChunk]:
    """QuerySet чанков, разрешённых для просмотра данным пользователем."""
    base = KnowledgeChunk.objects.filter(
        document__status=KnowledgeDocument.Status.INDEXED
    )
    if _is_admin(user):
        return base
    return base.filter(
        document__visibility=KnowledgeDocument.Visibility.PUBLIC
    )
