from __future__ import annotations

import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import check_docker_runtime_env as checker  # noqa: E402


class DummyConnection:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_db_host_localhost_is_configuration_mismatch(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "5432")

    assert checker.main(["gunicorn"]) == 78


def test_database_url_localhost_is_configuration_mismatch(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://ai_platform_user:ai_platform_password@127.0.0.1:5432/ai_platform_db",
    )

    assert checker.main(["gunicorn"]) == 78


def test_missing_database_configuration_is_configuration_mismatch(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DB_HOST", raising=False)

    assert checker.main(["gunicorn"]) == 78


def test_celery_memory_broker_is_configuration_mismatch(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db:5432/app")
    monkeypatch.setenv("CELERY_BROKER_URL", "memory://")
    monkeypatch.setattr(checker.socket, "create_connection", lambda *args, **kwargs: DummyConnection())

    assert checker.main(["python", "-m", "celery", "-A", "electronics_network", "worker"]) == 78


def test_reachable_non_localhost_database_is_ok(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db:5432/app")
    monkeypatch.setenv("CELERY_BROKER_URL", "redis://redis:6379/0")
    monkeypatch.setattr(checker.socket, "create_connection", lambda *args, **kwargs: DummyConnection())

    assert checker.main(["gunicorn"]) == 0
