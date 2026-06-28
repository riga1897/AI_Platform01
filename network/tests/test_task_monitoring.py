"""
Tests for network.task_monitoring — Celery failure monitoring signals.

Coverage:
- on_task_failure increments cache counter
- on_task_failure captures Sentry event when streak >= threshold
- on_task_failure does NOT capture Sentry below threshold
- on_task_success resets the counter
- connect_task_monitoring registers signals (idempotent)
"""

from __future__ import annotations

import builtins
from unittest.mock import MagicMock, patch

import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def clear_cache():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


def _make_sender(name: str) -> MagicMock:
    sender = MagicMock()
    sender.name = name
    return sender


class TestOnTaskFailure:
    """on_task_failure signal handler."""

    def test_increments_counter_in_cache(self):
        from django.core.cache import cache

        from network.task_monitoring import _cache_key, on_task_failure

        sender = _make_sender("myapp.tasks.do_something")
        exc = RuntimeError("boom")

        on_task_failure(sender=sender, task_id="abc", exception=exc)

        assert cache.get(_cache_key("myapp.tasks.do_something")) == 1

    def test_accumulates_consecutive_failures(self):
        from django.core.cache import cache

        from network.task_monitoring import _cache_key, on_task_failure

        sender = _make_sender("myapp.tasks.do_something")
        exc = RuntimeError("boom")

        on_task_failure(sender=sender, task_id="1", exception=exc)
        on_task_failure(sender=sender, task_id="2", exception=exc)

        assert cache.get(_cache_key("myapp.tasks.do_something")) == 2

    def test_no_sentry_below_threshold(self):
        from network.task_monitoring import on_task_failure

        sender = _make_sender("myapp.tasks.do_something")
        exc = RuntimeError("boom")

        with patch("network.task_monitoring._capture_sentry_alert") as mock_sentry:
            with patch("django.conf.settings") as mock_settings:
                mock_settings.TASK_FAILURE_ALERT_THRESHOLD = 3
                mock_settings.TASK_FAILURE_ALERT_WINDOW_S = 3600
                on_task_failure(sender=sender, task_id="1", exception=exc)
                on_task_failure(sender=sender, task_id="2", exception=exc)
                mock_sentry.assert_not_called()

    def test_captures_sentry_at_threshold(self):
        from network.task_monitoring import _cache_key, on_task_failure

        sender = _make_sender("myapp.tasks.do_something")
        exc = RuntimeError("persistent failure")

        with patch("network.task_monitoring._capture_sentry_alert") as mock_sentry:
            with patch("network.task_monitoring._get_threshold", return_value=3):
                with patch("network.task_monitoring._get_window", return_value=3600):
                    from django.core.cache import cache

                    cache.set(_cache_key("myapp.tasks.do_something"), 2)
                    on_task_failure(sender=sender, task_id="3", exception=exc)

                    mock_sentry.assert_called_once_with("myapp.tasks.do_something", 3, exc)

    def test_no_sentry_beyond_threshold(self):
        """Alert fires exactly once (at == threshold); subsequent failures are silent."""
        from network.task_monitoring import _cache_key, on_task_failure

        sender = _make_sender("myapp.tasks.do_something")
        exc = RuntimeError("still failing")

        with patch("network.task_monitoring._capture_sentry_alert") as mock_sentry:
            with patch("network.task_monitoring._get_threshold", return_value=3):
                with patch("network.task_monitoring._get_window", return_value=3600):
                    from django.core.cache import cache

                    cache.set(_cache_key("myapp.tasks.do_something"), 5)
                    on_task_failure(sender=sender, task_id="4", exception=exc)

                    mock_sentry.assert_not_called()

    def test_different_tasks_have_independent_counters(self):
        from django.core.cache import cache

        from network.task_monitoring import _cache_key, on_task_failure

        sender_a = _make_sender("tasks.alpha")
        sender_b = _make_sender("tasks.beta")
        exc = ValueError("err")

        on_task_failure(sender=sender_a, task_id="1", exception=exc)
        on_task_failure(sender=sender_a, task_id="2", exception=exc)
        on_task_failure(sender=sender_b, task_id="3", exception=exc)

        assert cache.get(_cache_key("tasks.alpha")) == 2
        assert cache.get(_cache_key("tasks.beta")) == 1

    def test_logs_handler_error_when_cache_fails(self):
        from network.task_monitoring import on_task_failure

        sender = _make_sender("tasks.cache_broken")
        with patch("django.core.cache.cache.get", side_effect=RuntimeError("cache down")):
            with patch("network.task_monitoring._logger") as mock_logger:
                on_task_failure(sender=sender, task_id="1", exception=RuntimeError("boom"))

        mock_logger.exception.assert_called_once()


class TestOnTaskSuccess:
    """on_task_success signal handler."""

    def test_resets_counter_when_present(self):
        from django.core.cache import cache

        from network.task_monitoring import _cache_key, on_task_success

        cache.set(_cache_key("myapp.tasks.do_something"), 5)
        sender = _make_sender("myapp.tasks.do_something")
        on_task_success(sender=sender, result="ok")

        assert cache.get(_cache_key("myapp.tasks.do_something")) is None

    def test_no_error_when_counter_already_zero(self):
        from network.task_monitoring import on_task_success

        sender = _make_sender("myapp.tasks.fresh_task")
        on_task_success(sender=sender, result="ok")

    def test_only_resets_relevant_task(self):
        from django.core.cache import cache

        from network.task_monitoring import _cache_key, on_task_success

        cache.set(_cache_key("tasks.alpha"), 3)
        cache.set(_cache_key("tasks.beta"), 2)

        sender = _make_sender("tasks.alpha")
        on_task_success(sender=sender, result="done")

        assert cache.get(_cache_key("tasks.alpha")) is None
        assert cache.get(_cache_key("tasks.beta")) == 2

    def test_logs_handler_error_when_cache_fails(self):
        from network.task_monitoring import on_task_success

        sender = _make_sender("tasks.cache_broken")
        with patch("django.core.cache.cache.get", side_effect=RuntimeError("cache down")):
            with patch("network.task_monitoring._logger") as mock_logger:
                on_task_success(sender=sender, result="ok")

        mock_logger.exception.assert_called_once()


class TestConnectTaskMonitoring:
    """connect_task_monitoring — signal registration."""

    def test_idempotent_registration(self):
        from network.task_monitoring import connect_task_monitoring

        connect_task_monitoring()
        connect_task_monitoring()

    def test_signals_connected(self):
        from celery.signals import task_failure, task_success

        from network.task_monitoring import connect_task_monitoring

        connect_task_monitoring()

        failure_uids = [uid for (uid, _sender_id), _ref in task_failure.receivers]
        success_uids = [uid for (uid, _sender_id), _ref in task_success.receivers]

        assert "network.task_monitoring.on_task_failure" in failure_uids
        assert "network.task_monitoring.on_task_success" in success_uids


class TestMonitoringSettings:
    """Fallbacks for defensive settings access."""

    def test_threshold_falls_back_when_settings_import_fails(self):
        from network.task_monitoring import _get_threshold

        real_import = builtins.__import__

        def broken_import(name, *args, **kwargs):
            if name == "django.conf":
                raise RuntimeError("settings unavailable")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=broken_import):
            assert _get_threshold() == 3

    def test_window_falls_back_when_settings_import_fails(self):
        from network.task_monitoring import _get_window

        real_import = builtins.__import__

        def broken_import(name, *args, **kwargs):
            if name == "django.conf":
                raise RuntimeError("settings unavailable")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=broken_import):
            assert _get_window() == 3600


class TestCaptureSentryAlert:
    """_capture_sentry_alert — Sentry integration."""

    def test_calls_capture_message_when_sdk_available(self):
        from network.task_monitoring import _capture_sentry_alert

        mock_scope = MagicMock()
        mock_sdk = MagicMock()
        mock_sdk.new_scope.return_value.__enter__ = MagicMock(return_value=mock_scope)
        mock_sdk.new_scope.return_value.__exit__ = MagicMock(return_value=False)

        with patch.dict("sys.modules", {"sentry_sdk": mock_sdk}):
            _capture_sentry_alert("tasks.broken", 3, RuntimeError("x"))

        mock_sdk.capture_message.assert_called_once()
        args = mock_sdk.capture_message.call_args
        assert "tasks.broken" in args[0][0]
        assert args[1]["level"] == "critical"

    def test_does_not_raise_when_sentry_unavailable(self):
        """_capture_sentry_alert must not propagate exceptions when sentry_sdk is absent."""
        import sys

        from network.task_monitoring import _capture_sentry_alert

        saved = sys.modules.pop("sentry_sdk", None)
        try:
            with patch.dict("sys.modules", {"sentry_sdk": None}):
                _capture_sentry_alert("tasks.broken", 3, RuntimeError("no sentry"))
        finally:
            if saved is not None:
                sys.modules["sentry_sdk"] = saved
