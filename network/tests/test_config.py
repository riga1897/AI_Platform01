"""
Tests for the custom throttled exception handler.

Verifies that 429 responses include "retry_after_seconds" in the JSON body
alongside the standard "detail" message, and that the Retry-After HTTP header
is present on real endpoint responses, so API clients can back off gracefully.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from rest_framework import status
from rest_framework.exceptions import Throttled
from rest_framework.test import APIClient, APIRequestFactory

from network.auth_throttles import throttled_exception_handler


# ---------------------------------------------------------------------------
# Unit tests — throttled_exception_handler in isolation
# ---------------------------------------------------------------------------


class TestThrottledExceptionHandlerUnit:
    """Unit tests for throttled_exception_handler without HTTP round-trips."""

    def _context(self):
        factory = APIRequestFactory()
        request = factory.get("/")
        return {"request": request, "view": MagicMock()}

    def test_non_throttled_exception_returns_normal_response(self):
        """Non-429 exceptions pass through unchanged (no retry_after_seconds)."""
        from rest_framework.exceptions import NotFound

        exc = NotFound()
        ctx = self._context()
        response = throttled_exception_handler(exc, ctx)
        assert response is not None
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert "retry_after_seconds" not in response.data

    def test_throttled_with_wait_adds_retry_after_seconds(self):
        """Throttled(wait=42.3) → retry_after_seconds = ceil(42.3) = 43."""
        exc = Throttled(wait=42.3)
        ctx = self._context()
        response = throttled_exception_handler(exc, ctx)
        assert response is not None
        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert "retry_after_seconds" in response.data
        assert response.data["retry_after_seconds"] == 43

    def test_throttled_with_integer_wait(self):
        """Throttled(wait=60) → retry_after_seconds = 60."""
        exc = Throttled(wait=60)
        ctx = self._context()
        response = throttled_exception_handler(exc, ctx)
        assert response.data["retry_after_seconds"] == 60

    def test_throttled_with_none_wait(self):
        """Throttled(wait=None) → retry_after_seconds = None (no wait info)."""
        exc = Throttled(wait=None)
        ctx = self._context()
        response = throttled_exception_handler(exc, ctx)
        assert response is not None
        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert response.data["retry_after_seconds"] is None

    def test_throttled_detail_still_present(self):
        """detail key must be present alongside retry_after_seconds."""
        exc = Throttled(wait=10)
        ctx = self._context()
        response = throttled_exception_handler(exc, ctx)
        assert "detail" in response.data

    def test_throttled_zero_wait(self):
        """Throttled(wait=0) → retry_after_seconds = 0 (ceil of 0 is 0)."""
        exc = Throttled(wait=0)
        ctx = self._context()
        response = throttled_exception_handler(exc, ctx)
        assert response.data["retry_after_seconds"] == 0

    def test_throttled_fractional_wait_rounds_up(self):
        """Throttled(wait=0.1) → retry_after_seconds = 1 (always rounds up)."""
        exc = Throttled(wait=0.1)
        ctx = self._context()
        response = throttled_exception_handler(exc, ctx)
        assert response.data["retry_after_seconds"] == 1


# ---------------------------------------------------------------------------
# Integration tests — real HTTP round-trips via throttle override
# ---------------------------------------------------------------------------


LOGIN_URL = "/auth/login/"
PASSWORD_RESET_URL = "/auth/password/reset/"


@pytest.mark.django_db
class TestRetryAfterOnLogin:
    """
    Verify retry_after_seconds appears in 429 body on the login endpoint
    and that the Retry-After HTTP header is also present.

    We patch the throttle's allow_request to return False so the test doesn't
    need to fire many real requests.
    """

    def test_login_429_has_retry_after_seconds(self):
        client = APIClient()
        with patch(
            "network.auth_throttles.LoginRateThrottle.allow_request",
            return_value=False,
        ), patch(
            "network.auth_throttles.LoginRateThrottle.wait",
            return_value=30.5,
        ):
            response = client.post(LOGIN_URL, {"email": "x@x.com", "password": "pw"})

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        data = response.json()
        assert "retry_after_seconds" in data
        assert data["retry_after_seconds"] == 31  # ceil(30.5)

    def test_login_429_has_retry_after_http_header(self):
        """DRF must also set the Retry-After HTTP header on throttled responses."""
        client = APIClient()
        with patch(
            "network.auth_throttles.LoginRateThrottle.allow_request",
            return_value=False,
        ), patch(
            "network.auth_throttles.LoginRateThrottle.wait",
            return_value=10.0,
        ):
            response = client.post(LOGIN_URL, {"email": "x@x.com", "password": "pw"})

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert "Retry-After" in response

    def test_login_429_has_detail(self):
        client = APIClient()
        with patch(
            "network.auth_throttles.LoginRateThrottle.allow_request",
            return_value=False,
        ), patch(
            "network.auth_throttles.LoginRateThrottle.wait",
            return_value=10.0,
        ):
            response = client.post(LOGIN_URL, {"email": "x@x.com", "password": "pw"})

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        data = response.json()
        assert "detail" in data


@pytest.mark.django_db
class TestRetryAfterOnPasswordReset:
    """Verify retry_after_seconds appears in 429 body on the password-reset endpoint."""

    def test_password_reset_429_has_retry_after_seconds(self):
        client = APIClient()
        with patch(
            "network.auth_throttles.LoginRateThrottle.allow_request",
            return_value=False,
        ), patch(
            "network.auth_throttles.LoginRateThrottle.wait",
            return_value=120.0,
        ):
            response = client.post(PASSWORD_RESET_URL, {"email": "x@x.com"})

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        data = response.json()
        assert "retry_after_seconds" in data
        assert data["retry_after_seconds"] == 120

    def test_password_reset_429_has_retry_after_http_header(self):
        """The Retry-After HTTP header must be present on throttled password-reset responses."""
        client = APIClient()
        with patch(
            "network.auth_throttles.LoginRateThrottle.allow_request",
            return_value=False,
        ), patch(
            "network.auth_throttles.LoginRateThrottle.wait",
            return_value=60.0,
        ):
            response = client.post(PASSWORD_RESET_URL, {"email": "x@x.com"})

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert "Retry-After" in response

    def test_password_reset_429_retry_after_none_when_wait_unknown(self):
        """When the throttle cannot determine wait time, retry_after_seconds is None."""
        client = APIClient()
        with patch(
            "network.auth_throttles.LoginRateThrottle.allow_request",
            return_value=False,
        ), patch(
            "network.auth_throttles.LoginRateThrottle.wait",
            return_value=None,
        ):
            response = client.post(PASSWORD_RESET_URL, {"email": "x@x.com"})

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        data = response.json()
        assert "retry_after_seconds" in data
        assert data["retry_after_seconds"] is None
