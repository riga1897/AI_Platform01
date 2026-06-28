"""
Тесты auth_throttles._get_client_ip — edge cases с невалидными IP-адресами.

Покрывают строки 38-39 (невалидный X-Forwarded-For → fallback к REMOTE_ADDR)
и 44-45 (невалидный REMOTE_ADDR → 'anonymous').
"""

from __future__ import annotations

from django.test import RequestFactory

from network.auth_throttles import _get_client_ip


class TestGetClientIp:
    """Тесты вспомогательной функции _get_client_ip."""

    def setup_method(self) -> None:
        self.factory = RequestFactory()

    def test_valid_xff_returns_ip(self) -> None:
        request = self.factory.get("/")
        request.META["HTTP_X_FORWARDED_FOR"] = "203.0.113.5, 10.0.0.1"
        assert _get_client_ip(request) == "203.0.113.5"

    def test_invalid_xff_falls_back_to_remote_addr(self) -> None:
        """Невалидный XFF → переходит к REMOTE_ADDR (строки 38-39)."""
        request = self.factory.get("/")
        request.META["HTTP_X_FORWARDED_FOR"] = "not-an-ip"
        request.META["REMOTE_ADDR"] = "192.168.1.1"
        assert _get_client_ip(request) == "192.168.1.1"

    def test_invalid_remote_addr_returns_anonymous(self) -> None:
        """Невалидный REMOTE_ADDR → 'anonymous' (строки 44-45)."""
        request = self.factory.get("/")
        request.META.pop("HTTP_X_FORWARDED_FOR", None)
        request.META["REMOTE_ADDR"] = "invalid-addr"
        assert _get_client_ip(request) == "anonymous"

    def test_invalid_xff_and_invalid_remote_addr_returns_anonymous(self) -> None:
        """Оба невалидны → 'anonymous'."""
        request = self.factory.get("/")
        request.META["HTTP_X_FORWARDED_FOR"] = "bad-xff"
        request.META["REMOTE_ADDR"] = "bad-remote"
        assert _get_client_ip(request) == "anonymous"

    def test_valid_remote_addr_no_xff(self) -> None:
        request = self.factory.get("/")
        request.META.pop("HTTP_X_FORWARDED_FOR", None)
        request.META["REMOTE_ADDR"] = "10.10.10.10"
        assert _get_client_ip(request) == "10.10.10.10"
