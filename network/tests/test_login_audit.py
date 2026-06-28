"""
Тесты аудита входов (0.5.5).

Проверяют:
- Успешный вход → запись LoginAudit с success=True, IP и User-Agent
- Неверный пароль → запись LoginAudit с success=False, failure_reason=invalid_credentials
- B2B без 2FA setup → запись success=False, failure_reason=2fa_setup_required
- 2FA: отсутствует totp_code → success=False, failure_reason=totp_code_missing
- 2FA: неверный totp_code → success=False, failure_reason=invalid_totp
- GET /api/v1/me/login-history/ возвращает только записи текущего пользователя
- GET /api/v1/me/login-history/ возвращает 20 записей на страницу с пагинацией
- GET /api/v1/me/login-history/?page=2 → вторая страница
- Неаутентифицированный запрос к /api/v1/me/login-history/ → 401/403
- Ответ содержит поля пагинации: count, next, previous, results
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.test import APIClient

from network.models import LoginAudit, UserProfile
from network.tests.factories import UserFactory

LOGIN_URL = "/auth/login/"
LOGIN_HISTORY_URL = "/api/v1/me/login-history/"


def _make_user(account_type: str = UserProfile.AccountType.CUSTOMER, two_factor_enabled: bool = False):
    user = UserFactory(is_active=True)
    user.set_password("pass1234")
    user.save()
    profile = user.profile
    profile.account_type = account_type
    profile.two_factor_enabled = two_factor_enabled
    profile.save()
    return user


def _client_with_ua(user_agent: str = "TestAgent/1.0") -> APIClient:
    client = APIClient()
    client.credentials(HTTP_USER_AGENT=user_agent)
    return client


@pytest.mark.django_db
class TestLoginAuditRecording:
    """LoginAudit записывается при каждой попытке входа."""

    def test_successful_login_creates_audit_success_true(self) -> None:
        """Успешный вход → LoginAudit с success=True."""
        user = _make_user()
        APIClient().post(LOGIN_URL, {"email": user.email, "password": "pass1234"})

        audit = LoginAudit.objects.filter(user=user).last()
        assert audit is not None
        assert audit.success is True
        assert audit.failure_reason == ""

    def test_successful_login_captures_user_agent(self) -> None:
        """Успешный вход → user_agent сохранён в аудите."""
        user = _make_user()
        client = APIClient()
        client.post(
            LOGIN_URL,
            {"email": user.email, "password": "pass1234"},
            HTTP_USER_AGENT="MyBrowser/2.0",
        )

        audit = LoginAudit.objects.filter(user=user, success=True).last()
        assert audit is not None
        assert "MyBrowser" in audit.user_agent

    def test_invalid_password_creates_audit_failure(self) -> None:
        """Неверный пароль → LoginAudit с success=False, failure_reason=invalid_credentials."""
        user = _make_user()
        APIClient().post(LOGIN_URL, {"email": user.email, "password": "wrong"})

        audit = LoginAudit.objects.filter(success=False).last()
        assert audit is not None
        assert audit.success is False
        assert audit.failure_reason == "invalid_credentials"

    def test_invalid_credentials_audit_user_is_none_for_unknown_email(self) -> None:
        """При неверных credentials с несуществующим email → user=None в аудите."""
        APIClient().post(LOGIN_URL, {"email": "nobody@example.com", "password": "wrong"})

        audit = LoginAudit.objects.filter(success=False, failure_reason="invalid_credentials").last()
        assert audit is not None
        assert audit.user is None

    def test_invalid_password_audit_links_known_user(self) -> None:
        """Неверный пароль для существующего email → аудит привязан к пользователю."""
        user = _make_user()
        APIClient().post(LOGIN_URL, {"email": user.email, "password": "totally-wrong"})

        audit = LoginAudit.objects.filter(success=False, failure_reason="invalid_credentials").last()
        assert audit is not None
        assert audit.user == user

    def test_b2b_without_2fa_setup_audit(self) -> None:
        """B2B без 2FA → success=False, failure_reason=2fa_setup_required."""
        user = _make_user(account_type=UserProfile.AccountType.B2B, two_factor_enabled=False)
        APIClient().post(LOGIN_URL, {"email": user.email, "password": "pass1234"})

        audit = LoginAudit.objects.filter(user=user).last()
        assert audit is not None
        assert audit.success is False
        assert audit.failure_reason == "2fa_setup_required"

    def test_missing_totp_code_audit(self) -> None:
        """2FA включена, нет totp_code → success=False, failure_reason=totp_code_missing."""
        user = _make_user(account_type=UserProfile.AccountType.CUSTOMER, two_factor_enabled=True)
        TOTPDevice.objects.create(user=user, name="test", confirmed=True)
        APIClient().post(LOGIN_URL, {"email": user.email, "password": "pass1234"})

        audit = LoginAudit.objects.filter(user=user).last()
        assert audit is not None
        assert audit.success is False
        assert audit.failure_reason == "totp_code_missing"

    def test_invalid_totp_code_audit(self) -> None:
        """Неверный TOTP-код → success=False, failure_reason=invalid_totp."""
        user = _make_user(account_type=UserProfile.AccountType.CUSTOMER, two_factor_enabled=True)
        TOTPDevice.objects.create(user=user, name="test", confirmed=True)

        with patch.object(TOTPDevice, "verify_token", return_value=False):
            APIClient().post(
                LOGIN_URL,
                {"email": user.email, "password": "pass1234", "totp_code": "000000"},
            )

        audit = LoginAudit.objects.filter(user=user).last()
        assert audit is not None
        assert audit.success is False
        assert audit.failure_reason == "invalid_totp"

    def test_successful_totp_audit(self) -> None:
        """Верный TOTP-код → success=True."""
        user = _make_user(account_type=UserProfile.AccountType.CUSTOMER, two_factor_enabled=True)
        TOTPDevice.objects.create(user=user, name="test", confirmed=True)

        with patch.object(TOTPDevice, "verify_token", return_value=True):
            APIClient().post(
                LOGIN_URL,
                {"email": user.email, "password": "pass1234", "totp_code": "123456"},
            )

        audit = LoginAudit.objects.filter(user=user).last()
        assert audit is not None
        assert audit.success is True

    def test_ip_address_captured(self) -> None:
        """IP-адрес сохраняется в аудите."""
        user = _make_user()
        client = APIClient()
        client.post(
            LOGIN_URL,
            {"email": user.email, "password": "pass1234"},
            REMOTE_ADDR="192.168.1.100",
        )

        audit = LoginAudit.objects.filter(user=user, success=True).last()
        assert audit is not None
        assert audit.ip_address == "192.168.1.100"

    def test_x_forwarded_for_takes_priority(self) -> None:
        """X-Forwarded-For используется вместо REMOTE_ADDR."""
        user = _make_user()
        client = APIClient()
        client.post(
            LOGIN_URL,
            {"email": user.email, "password": "pass1234"},
            REMOTE_ADDR="10.0.0.1",
            HTTP_X_FORWARDED_FOR="203.0.113.42, 10.0.0.1",
        )

        audit = LoginAudit.objects.filter(user=user, success=True).last()
        assert audit is not None
        assert audit.ip_address == "203.0.113.42"


@pytest.mark.django_db
class TestLoginHistoryEndpoint:
    """GET /api/v1/me/login-history/ — история входов текущего пользователя."""

    def _auth_client(self, user) -> APIClient:
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_returns_own_audit_records_only(self) -> None:
        """Эндпоинт возвращает только записи текущего пользователя."""
        user = _make_user()
        other = _make_user()
        LoginAudit.objects.create(user=user, success=True)
        LoginAudit.objects.create(user=other, success=True)

        resp = self._auth_client(user).get(LOGIN_HISTORY_URL)

        assert resp.status_code == status.HTTP_200_OK
        results = resp.data["results"]
        assert len(results) == 1
        assert results[0]["success"] is True

    def test_returns_at_most_20_records_per_page(self) -> None:
        """Первая страница возвращает не более 20 записей (page_size=20)."""
        user = _make_user()
        for _ in range(25):
            LoginAudit.objects.create(user=user, success=True)

        resp = self._auth_client(user).get(LOGIN_HISTORY_URL)

        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["count"] == 25
        assert len(resp.data["results"]) == 20

    def test_pagination_second_page(self) -> None:
        """Вторая страница возвращает оставшиеся записи."""
        user = _make_user()
        for _ in range(25):
            LoginAudit.objects.create(user=user, success=True)

        resp = self._auth_client(user).get(LOGIN_HISTORY_URL + "?page=2")

        assert resp.status_code == status.HTTP_200_OK
        assert len(resp.data["results"]) == 5

    def test_unauthenticated_returns_401_or_403(self) -> None:
        """Неаутентифицированный запрос → 401 или 403."""
        resp = APIClient().get(LOGIN_HISTORY_URL)
        assert resp.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

    def test_response_fields(self) -> None:
        """Поля ответа: id, ip_address, user_agent, timestamp, success, failure_reason."""
        user = _make_user()
        LoginAudit.objects.create(
            user=user,
            ip_address="1.2.3.4",
            user_agent="TestAgent",
            success=False,
            failure_reason="invalid_credentials",
        )

        resp = self._auth_client(user).get(LOGIN_HISTORY_URL)

        assert resp.status_code == status.HTTP_200_OK
        record = resp.data["results"][0]
        assert "id" in record
        assert "ip_address" in record
        assert "user_agent" in record
        assert "timestamp" in record
        assert "success" in record
        assert "failure_reason" in record

    def test_empty_history_returns_empty_list(self) -> None:
        """Пустая история → пустой список, не ошибка."""
        user = _make_user()
        resp = self._auth_client(user).get(LOGIN_HISTORY_URL)
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["results"] == []
        assert resp.data["count"] == 0

    def test_response_has_pagination_fields(self) -> None:
        """Ответ содержит поля пагинации: count, next, previous, results."""
        user = _make_user()
        resp = self._auth_client(user).get(LOGIN_HISTORY_URL)
        assert resp.status_code == status.HTTP_200_OK
        assert "count" in resp.data
        assert "results" in resp.data
        assert "next" in resp.data
        assert "previous" in resp.data
