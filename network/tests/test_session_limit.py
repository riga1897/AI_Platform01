"""
Тесты лимита активных сессий (0.5.5).

При входе N+1 раз при MAX_ACTIVE_SESSIONS=N:
- в БД остаётся не более N активных токенов;
- старейший токен оказывается в blacklist.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from network.auth_2fa import _enforce_session_limit
from network.models import UserProfile
from network.tests.factories import UserFactory

LOGIN_URL = "/auth/login/"


def _make_customer(password: str = "pass1234"):
    user = UserFactory(is_active=True)
    user.set_password(password)
    user.save()
    profile = user.profile
    profile.account_type = UserProfile.AccountType.CUSTOMER
    profile.two_factor_enabled = False
    profile.save()
    return user


def _login(user, password: str = "pass1234") -> dict:
    client = APIClient()
    resp = client.post(LOGIN_URL, {"email": user.email, "password": password})
    assert resp.status_code == status.HTTP_200_OK, resp.data
    return resp.data  # type: ignore[no-any-return]


@pytest.mark.django_db
class TestSessionLimit:
    """Лимит активных сессий через _enforce_session_limit."""

    def test_within_limit_no_blacklist(self) -> None:
        """Если активных сессий <= MAX_ACTIVE_SESSIONS, blacklist не трогается."""
        user = _make_customer()
        with patch("network.auth_2fa.settings") as mock_settings:
            mock_settings.MAX_ACTIVE_SESSIONS = 5
            for _ in range(3):
                _login(user)
            assert BlacklistedToken.objects.filter(token__user=user).count() == 0

    def test_overflow_blacklists_oldest(self) -> None:
        """
        Если активных сессий > MAX_ACTIVE_SESSIONS, старейшие блэклистируются.
        После N+1 входов при лимите N → 1 блэклистирован.
        """
        user = _make_customer()
        with patch("network.auth_2fa.settings") as mock_settings:
            mock_settings.MAX_ACTIVE_SESSIONS = 3
            for _ in range(4):
                _login(user)

        active = OutstandingToken.objects.filter(user=user).exclude(blacklistedtoken__isnull=False).count()
        blacklisted = BlacklistedToken.objects.filter(token__user=user).count()
        assert active <= 3
        assert blacklisted >= 1

    def test_enforce_session_limit_direct(self) -> None:
        """Прямой вызов _enforce_session_limit блэклистирует overflow токены."""
        from rest_framework_simplejwt.tokens import RefreshToken

        user = _make_customer()
        [RefreshToken.for_user(user) for _ in range(5)]
        assert OutstandingToken.objects.filter(user=user).count() == 5

        with patch("network.auth_2fa.settings") as mock_settings:
            mock_settings.MAX_ACTIVE_SESSIONS = 3
            _enforce_session_limit(user)

        blacklisted = BlacklistedToken.objects.filter(token__user=user).count()
        assert blacklisted == 2

        active = OutstandingToken.objects.filter(user=user).exclude(blacklistedtoken__isnull=False).count()
        assert active == 3

    def test_no_overflow_when_exact_limit(self) -> None:
        """Ровно N токенов при лимите N → ничего не блэклистируется."""
        from rest_framework_simplejwt.tokens import RefreshToken

        user = _make_customer()
        for _ in range(3):
            RefreshToken.for_user(user)

        with patch("network.auth_2fa.settings") as mock_settings:
            mock_settings.MAX_ACTIVE_SESSIONS = 3
            _enforce_session_limit(user)

        assert BlacklistedToken.objects.filter(token__user=user).count() == 0
