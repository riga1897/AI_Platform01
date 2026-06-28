"""
Healthcheck endpoints for liveness and readiness probes.

/healthz/        — liveness: app is alive
/readyz/         — readiness: DB connection OK + no pending migrations + Celery worker alive
/worker-healthz/ — Celery broker connectivity check
"""

import redis
from django.conf import settings
from django.db import OperationalError, connection
from django.db.migrations.executor import MigrationExecutor
from django.http import JsonResponse


def healthz(request):
    """Liveness probe — always 200 if the app is running."""
    response = JsonResponse({"status": "ok"})
    response["Cache-Control"] = "no-store"
    return response


def _check_celery(checks: dict) -> int:
    """
    Pings the Celery worker pool with a 2-second timeout.

    Returns 503 if no workers respond.
    Skips the check (adds "celery": "skipped") when the CELERY_BROKER_URL environment
    variable is not explicitly set (the auto-computed value from DATABASE_URL is not
    sufficient — an operator must consciously configure a broker to enable this probe).
    """
    import os

    broker_url = (
        os.environ.get("CELERY_BROKER_URL")
        or getattr(settings, "CELERY_BROKER_URL", "")
        or ""
    ).strip()
    if not broker_url:
        checks["celery"] = "skipped"
        return 200
    if broker_url.startswith("memory://") or broker_url.startswith("sqla+"):
        checks["celery"] = "skipped"
        return 200

    try:
        from electronics_network.celery import app as celery_app

        result = celery_app.control.inspect(timeout=2).ping()
        if result:
            checks["celery"] = "ok"
            return 200
        else:
            checks["celery"] = "error"
            return 503
    except Exception:
        checks["celery"] = "error"
        return 503


def readyz(request):
    """
    Readiness probe — checks DB connectivity, migration state, and Celery worker liveness.

    Returns 200 if everything is ready, 503 otherwise.
    """
    checks: dict[str, str] = {"status": "ok"}
    http_status = 200

    try:
        connection.ensure_connection()
        checks["db"] = "ok"
    except OperationalError:
        checks["db"] = "error"
        checks["status"] = "error"
        http_status = 503

    if http_status == 200:
        try:
            executor = MigrationExecutor(connection)
            plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
            if plan:
                checks["migrations"] = "pending"
                checks["status"] = "error"
                http_status = 503
            else:
                checks["migrations"] = "ok"
        except Exception:
            checks["migrations"] = "error"
            checks["status"] = "error"
            http_status = 503

    celery_status = _check_celery(checks)
    if celery_status == 503:
        checks["status"] = "error"
        http_status = 503

    response = JsonResponse(checks, status=http_status)
    response["Cache-Control"] = "no-store"
    return response


def worker_healthz(request):
    """
    Celery broker health-check.

    Reports broker type and connectivity:
    - broker_type: "redis" | "sqla" | "unknown"
    - status: "ok" | "degraded" | "error"

    In dev/preprod, also returns:
    - broker_url: configured URL (password always redacted)
    - detail: human-readable explanation for non-ok statuses

    In prod, broker_url and detail are omitted to avoid leaking
    internal infrastructure metadata to unauthenticated callers.

    "degraded" means SQLAlchemy broker is in use — functional but not
    recommended for production (lacks visibility_timeout).

    Returns 200 for ok/degraded (tasks can still be queued), 503 for error.
    """
    from electronics_network.config import app_settings

    is_prod = app_settings.environment == "prod"
    broker_url: str = getattr(settings, "CELERY_BROKER_URL", "") or ""

    if broker_url.startswith("redis://") or broker_url.startswith("rediss://"):
        broker_type = "redis"
    elif broker_url.startswith("sqla+"):
        broker_type = "sqla"
    elif broker_url.startswith("memory://"):
        broker_type = "memory"
    else:
        broker_type = "unknown"

    checks: dict = {"broker_type": broker_type}

    if not is_prod:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(broker_url)
            if parsed.password:
                safe_netloc = parsed.netloc.replace(f":{parsed.password}@", ":***@")
                checks["broker_url"] = parsed._replace(netloc=safe_netloc).geturl()
            else:
                checks["broker_url"] = broker_url
        except Exception:
            checks["broker_url"] = broker_url

    if broker_type == "redis":
        try:
            client = redis.Redis.from_url(broker_url, socket_connect_timeout=2, socket_timeout=2)
            client.ping()
            checks["status"] = "ok"
            http_status = 200
        except Exception as exc:
            checks["status"] = "error"
            if not is_prod:
                checks["detail"] = str(exc)
            http_status = 503
    elif broker_type == "sqla":
        checks["status"] = "degraded"
        if not is_prod:
            checks["detail"] = (
                "SQLAlchemy broker is functional but not recommended for production. "
                "Set CELERY_BROKER_URL=redis://redis:6379/0 for better reliability."
            )
        http_status = 200
    elif broker_type == "memory":
        checks["status"] = "skipped"
        if not is_prod:
            checks["detail"] = (
                "In-memory broker (memory://) is used for dev/Replit — "
                "background tasks run synchronously via fallback. No action needed."
            )
        http_status = 200
    else:
        checks["status"] = "error"
        if not is_prod:
            checks["detail"] = "CELERY_BROKER_URL is not set or uses an unrecognised scheme."
        http_status = 503

    response = JsonResponse(checks, status=http_status)
    response["Cache-Control"] = "no-store"
    return response
