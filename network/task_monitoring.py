"""
Celery task failure monitoring.

Listens to Celery task signals and surfaces consecutive failures to Sentry
so operations teams are alerted before data goes stale.

How it works
------------
- ``task_failure`` signal: increments a per-task-name consecutive-failure counter
  stored in Django's default cache (TTL: TASK_FAILURE_ALERT_WINDOW_S).
- ``task_success`` signal: resets the counter to 0.
- When the counter reaches TASK_FAILURE_ALERT_THRESHOLD, a Sentry event is
  captured (``capture_message`` at CRITICAL level) so on-call staff is notified.

The default threshold is 3 consecutive failures, configurable via
``TASK_FAILURE_ALERT_THRESHOLD`` in Django settings (integer).
The counter resets automatically after ``TASK_FAILURE_ALERT_WINDOW_S`` seconds
(default: 3600 — 1 hour) even without a successful run, preventing stale alerts.

Signals are connected in ``electronics_network/celery.py`` after the app is
configured, using the ``connect_task_monitoring()`` helper.
"""

from __future__ import annotations

import logging

_logger = logging.getLogger(__name__)

_COUNTER_PREFIX = "celery:fail_streak:"
_DEFAULT_THRESHOLD = 3
_DEFAULT_WINDOW_S = 3600


def _get_threshold() -> int:
    try:
        from django.conf import settings

        return int(getattr(settings, "TASK_FAILURE_ALERT_THRESHOLD", _DEFAULT_THRESHOLD))
    except Exception:
        return _DEFAULT_THRESHOLD


def _get_window() -> int:
    try:
        from django.conf import settings

        return int(getattr(settings, "TASK_FAILURE_ALERT_WINDOW_S", _DEFAULT_WINDOW_S))
    except Exception:
        return _DEFAULT_WINDOW_S


def _cache_key(task_name: str) -> str:
    return f"{_COUNTER_PREFIX}{task_name}"


def _capture_sentry_alert(task_name: str, streak: int, exc: BaseException | None) -> None:
    """Send a Sentry message at CRITICAL level for a repeated task failure."""
    try:
        import sentry_sdk

        with sentry_sdk.new_scope() as scope:
            scope.set_tag("celery.task_name", task_name)
            scope.set_tag("celery.failure_streak", streak)
            scope.set_extra("exception", repr(exc))
            sentry_sdk.capture_message(
                f"Celery task '{task_name}' failed {streak} times in a row",
                level="critical",
                scope=scope,
            )
    except Exception:
        _logger.warning("Could not capture Sentry alert for task '%s'", task_name, exc_info=True)


def on_task_failure(sender, task_id: str, exception: BaseException, **kwargs) -> None:
    """
    Celery ``task_failure`` signal handler.

    Increments the consecutive-failure streak for this task name.
    When the streak reaches the configured threshold, captures a Sentry event.
    """
    task_name: str = getattr(sender, "name", str(sender)) or "unknown"
    threshold = _get_threshold()
    window = _get_window()

    try:
        from django.core.cache import cache

        key = _cache_key(task_name)
        streak: int = (cache.get(key) or 0) + 1
        cache.set(key, streak, timeout=window)

        _logger.warning(
            "Celery task '%s' failed (streak=%d, threshold=%d): %s",
            task_name,
            streak,
            threshold,
            exception,
        )

        if streak == threshold:
            _logger.error(
                "Celery task '%s' reached failure threshold (%d/%d) — alerting",
                task_name,
                streak,
                threshold,
            )
            _capture_sentry_alert(task_name, streak, exception)
    except Exception:
        _logger.exception("Error in on_task_failure handler for task '%s'", task_name)


def on_task_success(sender, result, **kwargs) -> None:
    """
    Celery ``task_success`` signal handler.

    Resets the consecutive-failure streak for this task name to zero.
    """
    task_name: str = getattr(sender, "name", str(sender)) or "unknown"
    try:
        from django.core.cache import cache

        key = _cache_key(task_name)
        prev: int = cache.get(key) or 0
        if prev:
            cache.delete(key)
            _logger.info(
                "Celery task '%s' succeeded — failure streak reset (was %d)",
                task_name,
                prev,
            )
    except Exception:
        _logger.exception("Error in on_task_success handler for task '%s'", task_name)


def connect_task_monitoring() -> None:
    """
    Connect Celery task-failure monitoring signals.

    Call once from ``electronics_network/celery.py`` after ``app`` is created.
    Safe to call multiple times — dispatch_uid prevents duplicate connections.
    """
    from celery.signals import task_failure, task_success

    task_failure.connect(
        on_task_failure,
        dispatch_uid="network.task_monitoring.on_task_failure",
    )
    task_success.connect(
        on_task_success,
        dispatch_uid="network.task_monitoring.on_task_success",
    )
    _logger.debug("Task failure monitoring signals connected.")
