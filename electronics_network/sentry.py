"""Sentry SDK initialization helper.

Вынесено в отдельный модуль из settings.py, чтобы можно было покрыть юнит-тестами
без повторного импорта settings (Django ругается, и init_sentry вызывался бы
только один раз на процесс).

Контракт:
    - DSN не задан → ничего не делаем, возвращаем False (dev-friendly).
    - DSN задан → инициализируем sentry_sdk с DjangoIntegration и
      send_default_pii=False, возвращаем True.
    - release передаётся в sentry_sdk.init только если он непустой — это
      позволяет dev-окружениям не привязываться к версии, а CI/прод — слать
      события с git SHA / тегом для группировки по релизу.
"""

from __future__ import annotations


def init_sentry(
    dsn: str,
    environment: str,
    traces_sample_rate: float,
    release: str = "",
) -> bool:
    """Инициализирует Sentry SDK, если задан DSN.

    Args:
        dsn: Sentry DSN (формат: https://<key>@<host>/<project>). Пустая строка → пропуск.
        environment: имя окружения (dev / preprod / prod) для группировки в Sentry.
        traces_sample_rate: доля трейсов от 0.0 до 1.0 для performance monitoring.
        release: версия релиза (git SHA / тег). Пустая строка → не передаётся в Sentry.

    Returns:
        True — Sentry инициализирован; False — пропущен (DSN не задан).
    """
    if not dsn:
        return False

    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration

    init_kwargs: dict[str, object] = {
        "dsn": dsn,
        "environment": environment,
        "traces_sample_rate": traces_sample_rate,
        "send_default_pii": False,
        "integrations": [DjangoIntegration()],
    }
    if release:
        init_kwargs["release"] = release

    sentry_sdk.init(**init_kwargs)
    return True
