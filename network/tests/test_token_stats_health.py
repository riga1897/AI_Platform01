"""
Tests for /api/v1/health/token-stats/ — JWT token table row-count endpoint.

Verifies:
- Admin-only access (non-admin → 403, unauthenticated → 401)
- Correct counts for outstanding, blacklisted, and expired tokens
- Cache-Control header is set to no-store
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken


URL = "/api/v1/health/token-stats/"


def _make_outstanding(user: User, *, delta: timedelta) -> OutstandingToken:
    """Creates an OutstandingToken with expires_at = now() + delta."""
    from rest_framework_simplejwt.tokens import RefreshToken

    token = RefreshToken.for_user(user)
    jti = str(token["jti"])
    expires_at = timezone.now() + delta

    obj, _ = OutstandingToken.objects.update_or_create(
        jti=jti,
        defaults={
            "user": user,
            "token": str(token),
            "created_at": timezone.now(),
            "expires_at": expires_at,
        },
    )
    return obj


@pytest.fixture
def admin_client():
    user = User.objects.create_superuser(username="admin_ts", password="pass", email="admin_ts@test.com")
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def regular_client():
    user = User.objects.create_user(username="regular_ts", password="pass")
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def anon_client():
    return APIClient()


@pytest.mark.django_db
class TestTokenStatsPermissions:
    def test_admin_gets_200(self, admin_client):
        response = admin_client.get(URL)
        assert response.status_code == 200

    def test_non_admin_gets_403(self, regular_client):
        response = regular_client.get(URL)
        assert response.status_code == 403

    def test_unauthenticated_gets_401(self, anon_client):
        response = anon_client.get(URL)
        assert response.status_code == 401


@pytest.mark.django_db
class TestTokenStatsCounts:
    def test_response_shape(self, admin_client):
        response = admin_client.get(URL)
        data = response.json()
        assert "outstanding_token_count" in data
        assert "blacklisted_token_count" in data
        assert "expired_token_count" in data

    def test_counts_all_zero_on_empty_db(self, admin_client):
        OutstandingToken.objects.all().delete()
        response = admin_client.get(URL)
        data = response.json()
        assert data["outstanding_token_count"] == 0
        assert data["blacklisted_token_count"] == 0
        assert data["expired_token_count"] == 0

    def test_outstanding_count_reflects_created_tokens(self, admin_client):
        user = User.objects.create_user(username="u_out", password="pass")
        OutstandingToken.objects.all().delete()
        _make_outstanding(user, delta=timedelta(days=7))
        _make_outstanding(user, delta=timedelta(days=14))

        response = admin_client.get(URL)
        data = response.json()
        assert data["outstanding_token_count"] == 2

    def test_expired_count_only_counts_past_tokens(self, admin_client):
        user = User.objects.create_user(username="u_exp", password="pass")
        OutstandingToken.objects.all().delete()
        _make_outstanding(user, delta=timedelta(days=-1))
        _make_outstanding(user, delta=timedelta(days=7))

        response = admin_client.get(URL)
        data = response.json()
        assert data["outstanding_token_count"] == 2
        assert data["expired_token_count"] == 1

    def test_blacklisted_count_reflects_blacklisted_tokens(self, admin_client):
        user = User.objects.create_user(username="u_bl", password="pass")
        OutstandingToken.objects.all().delete()
        token = _make_outstanding(user, delta=timedelta(days=7))
        BlacklistedToken.objects.create(token=token)

        response = admin_client.get(URL)
        data = response.json()
        assert data["blacklisted_token_count"] == 1

    def test_all_counts_correct_with_mixed_data(self, admin_client):
        user = User.objects.create_user(username="u_mix", password="pass")
        OutstandingToken.objects.all().delete()
        expired = _make_outstanding(user, delta=timedelta(days=-2))
        valid = _make_outstanding(user, delta=timedelta(days=7))
        BlacklistedToken.objects.create(token=valid)

        response = admin_client.get(URL)
        data = response.json()
        assert data["outstanding_token_count"] == 2
        assert data["expired_token_count"] == 1
        assert data["blacklisted_token_count"] == 1

        _ = expired

    def test_no_cache_header(self, admin_client):
        response = admin_client.get(URL)
        assert response["Cache-Control"] == "no-store"
