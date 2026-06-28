"""Django system checks для конфигурации AI-ассистента.

Проверки регистрируются в ``AiAssistantConfig.ready()`` и выводятся
в виде баннера на каждой странице Django-администратора при несоответствии
размерности эмбеддингов.
"""

from __future__ import annotations

import logging

import django.core.checks as django_checks
from django.core.checks import register
from django.db import connection

_log = logging.getLogger(__name__)

EMBEDDING_DIM_DB_MISMATCH_ID = "ai_assistant.W001"
EMBEDDING_DIM_PROVIDER_MISMATCH_ID = "ai_assistant.W002"

_MIGRATE_CMD_HINT = (
    "Выполните: python manage.py migrate_embedding_dim --dim <NEW_DIM> "
    "(в production добавьте --confirm). "
    "Подробнее: см. документацию команды migrate_embedding_dim."
)

_native_dims: dict[str, int] = {
    "yandexgpt": 256,
    "gigachat": 1024,
}


def _get_effective_provider() -> str:
    """Вернуть эффективный embedding-провайдер с учётом значения «auto»."""
    from electronics_network.config import app_settings  # noqa: PLC0415

    provider = app_settings.embedding_provider
    if provider == "auto":
        provider = app_settings.ai_provider
    return provider


def _get_configured_dim() -> int:
    """Вернуть EMBEDDING_DIM из настроек."""
    from electronics_network.config import app_settings  # noqa: PLC0415

    return int(app_settings.embedding_dim)


@register()
def check_embedding_dim_vs_db(app_configs, **kwargs):  # type: ignore[misc]
    """Проверить, что EMBEDDING_DIM совпадает с фактической размерностью в БД.

    Возвращает пустой список, если:
    - провайдер = fake (тесты / локальная отладка)
    - БД — SQLite (pgvector недоступен)
    - таблица ещё не создана (до первой миграции)
    - размерности совпадают
    """
    try:
        effective_provider = _get_effective_provider()

        if effective_provider == "fake":
            return []

        db_engine = connection.settings_dict.get("ENGINE", "")
        if "sqlite" in db_engine.lower():
            return []

        from ai_assistant.apps import _query_embedding_column_dim  # noqa: PLC0415

        db_dim = _query_embedding_column_dim(connection)
        if db_dim is None:
            return []

        configured_dim = _get_configured_dim()
        if db_dim == configured_dim:
            return []

        return [
            django_checks.Warning(
                f"EMBEDDING_DIM={configured_dim} не совпадает с фактической "
                f"размерностью колонки embedding в таблице "
                f"ai_assistant_knowledgechunk ({db_dim}). "
                f"Индексация и поиск по базе знаний будут завершаться ошибкой pgvector.",
                hint=_MIGRATE_CMD_HINT,
                id=EMBEDDING_DIM_DB_MISMATCH_ID,
            )
        ]
    except Exception as exc:
        _log.debug("check_embedding_dim_vs_db: пропущено (%s)", exc)
        return []


@register()
def check_embedding_dim_vs_provider(app_configs, **kwargs):  # type: ignore[misc]
    """Проверить, что EMBEDDING_DIM совпадает с нативной размерностью провайдера.

    Проверяет только провайдеров с известной фиксированной размерностью
    (yandexgpt=256, gigachat=1024). Остальные пропускаются.
    """
    try:
        effective_provider = _get_effective_provider()

        native_dim = _native_dims.get(effective_provider)
        if native_dim is None:
            return []

        configured_dim = _get_configured_dim()
        if native_dim == configured_dim:
            return []

        return [
            django_checks.Warning(
                f"EMBEDDING_PROVIDER={effective_provider!r} возвращает "
                f"{native_dim}-мерные векторы, но EMBEDDING_DIM={configured_dim}. "
                f"Задайте EMBEDDING_DIM={native_dim} и выполните миграцию "
                f"перед индексацией.",
                hint=_MIGRATE_CMD_HINT,
                id=EMBEDDING_DIM_PROVIDER_MISMATCH_ID,
            )
        ]
    except Exception as exc:
        _log.debug("check_embedding_dim_vs_provider: пропущено (%s)", exc)
        return []
