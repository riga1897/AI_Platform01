"""Тесты инициализации Sentry (electronics_network/sentry.py).

Проверяет ключевые гарантии:
- Без DSN init_sentry() возвращает False и не вызывает sentry_sdk.init.
- С DSN init_sentry() возвращает True и вызывает sentry_sdk.init с правильными
  параметрами (DjangoIntegration, send_default_pii=False).
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from electronics_network.sentry import init_sentry


class TestInitSentryWithoutDsn:
    """Без DSN: init пропускается, импорт sentry_sdk даже не делается."""

    def test_empty_dsn_returns_false(self) -> None:
        assert init_sentry(dsn="", environment="dev", traces_sample_rate=0.1) is False

    def test_empty_dsn_does_not_call_sentry_init(self) -> None:
        with patch("sentry_sdk.init") as mock_init:
            init_sentry(dsn="", environment="dev", traces_sample_rate=0.1)
        assert mock_init.call_count == 0


class TestInitSentryWithDsn:
    DSN = "https://abc123@o12345.ingest.sentry.io/67890"

    def test_with_dsn_returns_true(self) -> None:
        with patch("sentry_sdk.init"):
            assert init_sentry(dsn=self.DSN, environment="prod", traces_sample_rate=0.5) is True

    def test_with_dsn_calls_sentry_init_once(self) -> None:
        with patch("sentry_sdk.init") as mock_init:
            init_sentry(dsn=self.DSN, environment="prod", traces_sample_rate=0.5)
        assert mock_init.call_count == 1

    def test_with_dsn_passes_dsn_environment_and_sample_rate(self) -> None:
        with patch("sentry_sdk.init") as mock_init:
            init_sentry(dsn=self.DSN, environment="preprod", traces_sample_rate=0.25)
        kwargs = mock_init.call_args.kwargs
        assert kwargs["dsn"] == self.DSN
        assert kwargs["environment"] == "preprod"
        assert kwargs["traces_sample_rate"] == pytest.approx(0.25)

    def test_with_dsn_disables_pii(self) -> None:
        """send_default_pii=False — критично для GDPR (не отправляем email/IP в Sentry)."""
        with patch("sentry_sdk.init") as mock_init:
            init_sentry(dsn=self.DSN, environment="prod", traces_sample_rate=0.1)
        assert mock_init.call_args.kwargs["send_default_pii"] is False

    def test_with_dsn_uses_django_integration(self) -> None:
        """DjangoIntegration обязательна — без неё Sentry не ловит Django-исключения."""
        from sentry_sdk.integrations.django import DjangoIntegration

        with patch("sentry_sdk.init") as mock_init:
            init_sentry(dsn=self.DSN, environment="prod", traces_sample_rate=0.1)
        integrations = mock_init.call_args.kwargs["integrations"]
        assert any(isinstance(i, DjangoIntegration) for i in integrations)


class TestInitSentryRelease:
    DSN = "https://abc123@o12345.ingest.sentry.io/67890"

    def test_default_release_is_empty_and_not_passed(self) -> None:
        """Без release — поле не передаётся в Sentry (dev-friendly)."""
        with patch("sentry_sdk.init") as mock_init:
            init_sentry(dsn=self.DSN, environment="dev", traces_sample_rate=0.1)
        assert "release" not in mock_init.call_args.kwargs

    def test_empty_release_is_not_passed(self) -> None:
        with patch("sentry_sdk.init") as mock_init:
            init_sentry(dsn=self.DSN, environment="dev", traces_sample_rate=0.1, release="")
        assert "release" not in mock_init.call_args.kwargs

    def test_non_empty_release_is_passed(self) -> None:
        with patch("sentry_sdk.init") as mock_init:
            init_sentry(
                dsn=self.DSN,
                environment="prod",
                traces_sample_rate=0.1,
                release="electronics-network@abc1234",
            )
        assert mock_init.call_args.kwargs["release"] == "electronics-network@abc1234"
