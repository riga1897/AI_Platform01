#!/usr/bin/env python3
"""Fail fast with readable diagnostics when Docker env does not match infra."""

from __future__ import annotations

import os
import socket
import sys
from dataclasses import dataclass
from urllib.parse import urlparse


LOCALHOST_NAMES = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


@dataclass(frozen=True)
class DbTarget:
    host: str
    port: int
    source: str


def _print_block(title: str, lines: list[str]) -> None:
    print(f"=== [env-check] {title} ===", file=sys.stderr)
    for line in lines:
        print(line, file=sys.stderr)


def _db_target_from_env() -> DbTarget | None:
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if database_url:
        parsed = urlparse(database_url)
        return DbTarget(
            host=parsed.hostname or "",
            port=parsed.port or 5432,
            source="DATABASE_URL",
        )

    db_host = os.environ.get("DB_HOST", "").strip()
    db_port = os.environ.get("DB_PORT", "").strip() or "5432"
    if not db_host:
        return None

    try:
        port = int(db_port)
    except ValueError:
        port = 5432

    return DbTarget(host=db_host, port=port, source="DB_HOST/DB_PORT")


def _check_db_target(target: DbTarget | None) -> list[str]:
    if target is None:
        return [
            "Database connection is not configured.",
            "Set DATABASE_URL, or set DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD.",
        ]

    host = target.host.strip().lower()
    if host in LOCALHOST_NAMES:
        return [
            f"{target.source} points to {target.host!r}.",
            "Inside a Docker container, localhost is the container itself, not the Windows host and not the compose db service.",
            "Use DB_HOST=host.docker.internal for PostgreSQL running on the Windows host.",
            "Use DB_HOST=db or DATABASE_URL=postgresql://...@db:5432/... for the PostgreSQL service from docker-compose.yml.",
        ]

    try:
        with socket.create_connection((target.host, target.port), timeout=3):
            pass
    except OSError as exc:
        return [
            f"Cannot connect to PostgreSQL at {target.host}:{target.port} from this container.",
            f"Source: {target.source}.",
            f"Socket error: {exc}",
            "If PostgreSQL runs on the Windows host, use DB_HOST=host.docker.internal and make sure PostgreSQL listens on the host.",
            "If PostgreSQL runs in docker compose, use DB_HOST=db and make sure the db service is up and healthy.",
        ]

    return []


def _check_celery_broker(argv: list[str]) -> list[str]:
    command = " ".join(argv)
    broker_url = os.environ.get("CELERY_BROKER_URL", "").strip()
    is_celery_process = " celery " in f" {command} " or "celery" in argv

    if is_celery_process and (not broker_url or broker_url == "memory://"):
        return [
            "Celery is starting with CELERY_BROKER_URL unset or memory://.",
            "memory:// is process-local and does not work for separate Docker web/celery containers.",
            "Use CELERY_BROKER_URL=redis://redis:6379/0 when running the compose redis service.",
        ]

    return []


def main(argv: list[str]) -> int:
    errors: list[str] = []
    errors.extend(_check_db_target(_db_target_from_env()))
    errors.extend(_check_celery_broker(argv))

    if errors:
        _print_block("Configuration mismatch", errors)
        print("=== [env-check] Container stopped before Django startup. ===", file=sys.stderr)
        return 78

    _print_block("Configuration OK", ["Docker runtime environment matches the declared infrastructure."])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
