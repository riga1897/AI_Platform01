"""Конфигурация Django-приложения ai_assistant."""

from __future__ import annotations

import logging

from django.apps import AppConfig
from django.db import connection

_log = logging.getLogger(__name__)


class AiAssistantConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "ai_assistant"
    verbose_name = "AI-ассистент"

    def ready(self) -> None:  # pragma: no cover - вызывается Django при старте
        import ai_assistant.checks  # noqa: F401, PLC0415 — регистрирует системные проверки

        _check_embedding_dim_vs_db()
        _check_embedding_dim_vs_provider()
        _connect_signals()


def _connect_signals() -> None:
    """Подключить сигналы для автоматического обновления эмбеддингов."""
    from django.db.models.signals import post_save, pre_save

    from ai_assistant.models import KnowledgeDocument
    from ai_assistant.signals import (
        capture_document_file,
        reindex_knowledge_document,
        refresh_product_embedding,
    )

    pre_save.connect(
        capture_document_file,
        sender=KnowledgeDocument,
        dispatch_uid="ai_assistant.capture_document_file",
    )
    post_save.connect(
        reindex_knowledge_document,
        sender=KnowledgeDocument,
        dispatch_uid="ai_assistant.reindex_knowledge_document",
    )

    try:
        from network.models import Product  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover
        _log.warning("Could not connect product-embedding signal (network not installed): %s", exc)
        return

    try:
        post_save.connect(
            refresh_product_embedding,
            sender=Product,
            dispatch_uid="ai_assistant.refresh_product_embedding",
        )
    except Exception as exc:  # pragma: no cover
        _log.exception("Unexpected error connecting product-embedding signal: %s", exc)
        raise


def _check_embedding_dim_vs_provider() -> None:
    """
    Сравнить ``app_settings.embedding_dim`` с нативной размерностью выбранного провайдера.

    Проверка выполняется на основе статического словаря известных провайдеров
    (yandexgpt → 256, gigachat → 1024) без сетевых вызовов и без импорта
    классов провайдеров.

    Если размерности не совпадают — в dev/preprod логируется WARNING,
    в prod поднимается ``ImproperlyConfigured`` (приложение не стартует).

    Пропускается для провайдеров без известной нативной размерности (openai,
    openai_compatible, fake) и при ``EMBEDDING_PROVIDER=fake``.
    """
    from electronics_network.config import app_settings

    effective_provider = app_settings.embedding_provider
    if effective_provider == "auto":
        effective_provider = app_settings.ai_provider

    _NATIVE_DIMS: dict[str, int] = {
        "yandexgpt": 256,
        "gigachat": 1024,
    }

    native_dim = _NATIVE_DIMS.get(effective_provider)
    if native_dim is None:
        return

    configured_dim = int(app_settings.embedding_dim)
    if native_dim == configured_dim:
        return

    msg = (
        f"EMBEDDING_PROVIDER={effective_provider!r} возвращает {native_dim}-мерные векторы, "
        f"но EMBEDDING_DIM={configured_dim}. "
        f"Задайте EMBEDDING_DIM={native_dim} и выполните миграцию перед индексацией."
    )

    if app_settings.environment == "prod":
        from django.core.exceptions import ImproperlyConfigured

        raise ImproperlyConfigured(msg)

    _log.warning(msg)


def _check_embedding_dim_vs_db() -> None:
    """
    Сравнить ``app_settings.embedding_dim`` с фактической размерностью pgvector-колонки
    ``ai_assistant_knowledgechunk.embedding`` в базе данных.

    Если размерности не совпадают — логируется WARNING (в dev/preprod) или
    поднимается ``ImproperlyConfigured`` (в production), с указанием на команду
    ``migrate_embedding_dim``.

    Пропускается когда:
    - ``EMBEDDING_PROVIDER=fake`` (тесты / локальная отладка без сети)
    - БД — SQLite (pgvector недоступен)
    - Таблица ещё не создана (до первой миграции)
    - Возникла ошибка при запросе (не блокировать старт приложения из-за сбоя проверки)
    """
    from electronics_network.config import app_settings

    effective_provider = app_settings.embedding_provider
    if effective_provider == "auto":
        effective_provider = app_settings.ai_provider

    if effective_provider == "fake":
        return

    db_engine = connection.settings_dict.get("ENGINE", "")
    if "sqlite" in db_engine.lower():
        return

    db_dim = _query_embedding_column_dim(connection)
    if db_dim is None:
        return

    configured_dim = int(app_settings.embedding_dim)
    if db_dim == configured_dim:
        return

    msg = (
        f"EMBEDDING_DIM={configured_dim} не совпадает с фактической размерностью "
        f"колонки embedding в таблице ai_assistant_knowledgechunk ({db_dim}). "
        f"Выполните: python manage.py migrate_embedding_dim --dim {configured_dim} "
        f"(в production добавьте флаг --confirm). "
        f"Без этого индексация и поиск по базе знаний будут завершаться ошибкой pgvector."
    )

    if app_settings.environment == "prod":
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured(msg)

    _log.warning(msg)


def _query_embedding_column_dim(connection) -> int | None:
    """
    Вернуть фактическую размерность pgvector-колонки ``embedding``
    в таблице ``ai_assistant_knowledgechunk``, или ``None`` если запрос невозможен.

    Для pgvector ``pg_attribute.atttypmod`` хранит размерность напрямую
    (например, 1536 для ``vector(1536)``).
    Значение -1 означает «без ограничения» — возвращается ``None``.
    """
    sql = """
        SELECT a.atttypmod
        FROM pg_attribute a
        JOIN pg_class c ON a.attrelid = c.oid
        JOIN pg_namespace n ON c.relnamespace = n.oid
        WHERE c.relname = 'ai_assistant_knowledgechunk'
          AND a.attname = 'embedding'
          AND n.nspname = current_schema()
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql)
            row = cursor.fetchone()
    except Exception as exc:
        _log.debug("Не удалось запросить размерность колонки embedding: %s", exc)
        return None

    if row is None:
        return None

    atttypmod: int = row[0]
    if atttypmod is None or atttypmod < 0:
        return None

    return atttypmod
