"""
Корневой conftest.py — фикстуры, применяемые ко всем тестам проекта.
"""

from __future__ import annotations

import os
import traceback
import urllib.parse
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import pytest
from dotenv import dotenv_values, load_dotenv

_REPO_ROOT = Path(__file__).resolve().parent
_DOTENV_PATH = _REPO_ROOT / ".env"
_CLEANUP_ENV_KEYS = frozenset(
    {
        "DATABASE_URL",
        "DB_NAME",
        "DB_USER",
        "DB_PASSWORD",
        "DB_HOST",
        "DB_PORT",
        "TEST_DATABASE_URL",
        "PGMAINTENANCE_DB",
        "POSTGRES_MAINTENANCE_DB",
    }
)


def _load_dotenv_once() -> None:
    """Подмешивает переменные из ``.env`` в ``os.environ`` (без override существующих).

    Вызывается один раз при импорте модуля. Для очистки зависших test-БД в
    ``pytest_configure`` дополнительно используется ``_merged_env_for_stale_cleanup()``:
    там переменные из ``.env`` подмешиваются в локальный dict, если в процессе
    ещё нет ``DATABASE_URL`` / ``DB_*`` (типичный случай: pytest без export).
    """
    if _DOTENV_PATH.is_file():
        load_dotenv(_DOTENV_PATH, override=False)


_load_dotenv_once()


def _likely_inherited_os_environ() -> bool:
    """Грубая эвристика: «настоящий» процесс наследует типичные переменные ОС.

    При ``patch.dict(os.environ, ..., clear=True)`` в юнит-тестах их обычно нет;
    тогда **не** читаем ``.env`` в merge, чтобы не подмешивать реальный файл в моки.
    """
    e = os.environ
    return bool(
        e.get("PATH")
        or e.get("SYSTEMROOT")
        or e.get("WINDIR")
        or e.get("HOME")
        or e.get("USERPROFILE")
    )


def _merged_env_for_stale_cleanup() -> dict[str, str]:
    """Окружение для stale cleanup: ``os.environ`` + недостающие ключи из ``.env``.

    Уже заданные в ``os.environ`` ключи не перезаписываются (как ``load_dotenv(..., override=False)``).
    """
    out: dict[str, str] = dict(os.environ)
    if not _likely_inherited_os_environ():
        return out
    if not _DOTENV_PATH.is_file():
        return out
    for key, value in dotenv_values(_DOTENV_PATH).items():
        if not key or value is None:
            continue
        existing = (out.get(key) or "").strip()
        if key not in out or (not existing and key in _CLEANUP_ENV_KEYS):
            out[key] = value
    return out


def _app_database_url_for_cleanup(env: Mapping[str, str]) -> str:
    """DSN приложения для вычисления логического имени БД (как у pytest-django).

    Если задан ``TEST_DATABASE_URL``, под pytest Django переключает ``DATABASES`` на него —
    stale-имена вида ``test_<name>_gw*`` строятся от этого имени, а не от ``DATABASE_URL``.
    """
    test_url = (env.get("TEST_DATABASE_URL") or "").strip()
    if test_url:
        return test_url
    return _build_database_url(env)


def _sql_like_escape(fragment: str) -> str:
    return fragment.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _maintenance_database_name(env: Mapping[str, str]) -> str:
    return (env.get("PGMAINTENANCE_DB") or env.get("POSTGRES_MAINTENANCE_DB") or "postgres").strip() or "postgres"


def _maintenance_dsn_from_app_dsn(app_dsn: str, maintenance_db: str) -> str:
    parsed = urlparse(app_dsn)
    if parsed.scheme not in ("postgres", "postgresql"):
        return ""
    path = f"/{maintenance_db.lstrip('/')}"
    return urlunparse(
        (parsed.scheme, parsed.netloc, path, parsed.params, parsed.query, parsed.fragment)
    )


def _database_name_from_pg_dsn(app_dsn: str) -> str:
    parsed = urlparse(app_dsn)
    return (parsed.path or "").strip("/").split("/")[-1] if (parsed.path or "").strip("/") else ""


def _build_database_url(env: Mapping[str, str] | None = None) -> str:
    """Возвращает DSN для подключения к PostgreSQL.

    Приоритет:
    1. ``DATABASE_URL`` в переданном env (или os.environ).
    2. ``DB_*`` в переданном env (или os.environ).

    Возвращает пустую строку если нет ни одного из вариантов.
    """
    env_map: Mapping[str, str] = env if env is not None else os.environ

    url = env_map.get("DATABASE_URL", "")
    if url:
        return url

    db_name = env_map.get("DB_NAME", "")
    db_user = env_map.get("DB_USER", "")
    db_host = env_map.get("DB_HOST", "localhost")
    db_port = env_map.get("DB_PORT", "5432")
    db_password = env_map.get("DB_PASSWORD", "")

    if not (db_name and db_user):
        return ""

    password_part = f":{urllib.parse.quote(db_password, safe='')}" if db_password else ""
    return f"postgresql://{db_user}{password_part}@{db_host}:{db_port}/{db_name}"


def pytest_configure(config: pytest.Config) -> None:
    """Удаляет зависшие тестовые БД перед запуском параллельного прогона.

    При использовании pytest-xdist каждый воркер создаёт отдельную БД
    вида ``test_<dbname>_gw<N>``.  Если предыдущий прогон завершился
    аварийно (SIGKILL, таймаут агента), эти БД остаются и следующий запуск
    падает с «database … already exists».

    Хук выполняется только в процессе-мастере (не в воркерах xdist):
    присутствие ``config.workerinput`` означает, что мы находимся внутри
    воркера — в этом случае очистка не нужна.

    Подключение идёт к **служебной** БД (по умолчанию ``postgres``), а не к
    рабочей или тестовой, чтобы не держать сессию на удаляемой базе.

    Удаляются только ``test_<logical_dbname>`` и ``test_<logical_dbname>_gw*``,
    где ``logical_dbname`` — имя БД из ``TEST_DATABASE_URL`` (если есть) иначе
    из ``DATABASE_URL`` / ``DB_*``. Рабочая ``DB_NAME`` / имя из DSN **никогда**
    не попадает в список на DROP.
    """
    if hasattr(config, "workerinput"):
        return

    merged = _merged_env_for_stale_cleanup()
    app_dsn = _app_database_url_for_cleanup(merged)
    if not app_dsn:
        print(
            "\n[conftest] NOTE: no DATABASE_URL or DB_* env vars — "
            "skipping stale test-DB cleanup. "
            "Drop leftover test_* / test_*_gw* databases manually if needed."
        )
        return

    base_db = _database_name_from_pg_dsn(app_dsn)
    if not base_db:
        print(
            "\n[conftest] NOTE: could not parse database name from DSN — "
            "skipping stale test-DB cleanup."
        )
        return

    maintenance_db = _maintenance_database_name(merged)
    maintenance_url = _maintenance_dsn_from_app_dsn(app_dsn, maintenance_db)
    if not maintenance_url:
        print(
            "\n[conftest] NOTE: unsupported DSN scheme for PostgreSQL — "
            "skipping stale test-DB cleanup."
        )
        return

    conn = None
    try:
        import psycopg2
        from psycopg2 import sql as pgsql

        conn = psycopg2.connect(maintenance_url)
        conn.autocommit = True

        exact_test_db = f"test_{base_db}"
        like_gw = f"{_sql_like_escape(f'test_{base_db}_gw')}%"

        stale_dbs: list[str] = []
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT datname FROM pg_database
                WHERE datistemplate = false
                  AND (
                    datname = %s
                    OR datname LIKE %s ESCAPE '\\'
                  )
                """,
                (exact_test_db, like_gw),
            )
            stale_dbs = [row[0] for row in cur.fetchall()]

        protected = {base_db, maintenance_db, "postgres", "template0", "template1"}
        to_drop = [name for name in stale_dbs if name not in protected]

        for db_name in to_drop:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = %s AND pid <> pg_backend_pid()",
                    (db_name,),
                )
            with conn.cursor() as cur:
                cur.execute(
                    pgsql.SQL("DROP DATABASE IF EXISTS {}").format(
                        pgsql.Identifier(db_name)
                    )
                )

        if to_drop:
            print(
                f"\n[conftest] Dropped {len(to_drop)} stale test database(s): "
                + ", ".join(to_drop)
            )

    except Exception as exc:  # noqa: BLE001
        print(
            f"\n[conftest] WARNING: could not clean up stale test databases: "
            f"{type(exc).__name__}: {exc}\n"
            + traceback.format_exc()
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


@pytest.fixture(autouse=True)
def clear_throttle_cache() -> None:
    """Сбрасывает throttle-кэш перед каждым тестом.

    Без этого login-лимит (THROTTLE_LOGIN=10/hour) накапливается между
    тестами и между запусками pytest, вызывая 429 в тестах аудита входов
    и лимита сессий.  Фикстура находится здесь (корневой conftest.py),
    чтобы применяться ко всем тестам во всех поддиректориях.
    """
    from django.core.cache import cache

    cache.clear()
