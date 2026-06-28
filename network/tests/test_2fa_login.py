"""
Тесты 2FA-challenge в login flow (TwoFactorLoginView).

Проверяют:
- POST /auth/login/ без 2FA (CUSTOMER) → обычный JWT-ответ
- POST /auth/login/ B2B/EMPLOYEE без two_factor_enabled=True → requires_2fa_setup=true (без JWT/сессии)
- POST /auth/login/ с 2FA, без totp_code → requires_2fa=true (без JWT/сессии)
- POST /auth/login/ с 2FA, неверный totp_code → 400 (без JWT/сессии)
- POST /auth/login/ с 2FA, верный totp_code → JWT-ответ
- Regression: сессия НЕ создаётся при возврате requires_2fa/requires_2fa_setup

INN/KPP валидаторы Organization:
- INN: 10 или 12 цифр (юрлицо / ИП)
- KPP: 9 цифр или пусто
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.test import APIClient

from network.models import UserProfile
from network.tests.factories import UserFactory

LOGIN_URL = "/auth/login/"


def _login_payload(user) -> dict:
    return {"email": user.email, "password": "password123"}


def _make_user(account_type: str = UserProfile.AccountType.CUSTOMER, two_factor_enabled: bool = False):
    user = UserFactory(is_active=True)
    user.set_password("password123")
    user.save()
    profile = user.profile
    profile.account_type = account_type
    profile.two_factor_enabled = two_factor_enabled
    profile.save()
    return user


@pytest.mark.django_db
class TestTwoFactorLoginView:
    """POST /auth/login/ с TwoFactorLoginView — вся логика 2FA challenge."""

    def test_customer_without_2fa_returns_tokens(self) -> None:
        """CUSTOMER без 2FA → стандартный JWT-ответ (access + refresh)."""
        user = _make_user(account_type=UserProfile.AccountType.CUSTOMER)
        response = APIClient().post(LOGIN_URL, _login_payload(user))

        assert response.status_code == status.HTTP_200_OK
        assert "access" in response.data
        assert "refresh" in response.data
        assert response.data.get("requires_2fa") is not True

    def test_b2b_without_2fa_setup_gets_requires_2fa_setup(self) -> None:
        """B2B без two_factor_enabled=True → requires_2fa_setup=true, без JWT/сессии."""
        user = _make_user(account_type=UserProfile.AccountType.B2B, two_factor_enabled=False)
        response = APIClient().post(LOGIN_URL, _login_payload(user))

        assert response.status_code == status.HTTP_200_OK
        assert response.data.get("requires_2fa_setup") is True
        assert response.data.get("access") is None
        assert response.data.get("refresh") is None

    def test_employee_without_2fa_setup_gets_requires_2fa_setup(self) -> None:
        """EMPLOYEE без two_factor_enabled=True → requires_2fa_setup=true, без JWT/сессии."""
        user = _make_user(account_type=UserProfile.AccountType.EMPLOYEE, two_factor_enabled=False)
        response = APIClient().post(LOGIN_URL, _login_payload(user))

        assert response.status_code == status.HTTP_200_OK
        assert response.data.get("requires_2fa_setup") is True
        assert response.data.get("access") is None

    def test_2fa_enabled_without_code_gets_requires_2fa(self) -> None:
        """Пользователь с two_factor_enabled=True без totp_code → requires_2fa=true, без JWT/сессии."""
        user = _make_user(account_type=UserProfile.AccountType.CUSTOMER, two_factor_enabled=True)
        TOTPDevice.objects.create(user=user, name="test", confirmed=True)

        response = APIClient().post(LOGIN_URL, _login_payload(user))

        assert response.status_code == status.HTTP_200_OK
        assert response.data.get("requires_2fa") is True
        assert response.data.get("access") is None

    def test_2fa_enabled_with_wrong_code_returns_400(self) -> None:
        """2FA включена, неверный totp_code → 400, без JWT/сессии."""
        user = _make_user(account_type=UserProfile.AccountType.CUSTOMER, two_factor_enabled=True)
        TOTPDevice.objects.create(user=user, name="test", confirmed=True)

        with patch.object(TOTPDevice, "verify_token", return_value=False):
            response = APIClient().post(
                LOGIN_URL,
                {**_login_payload(user), "totp_code": "000000"},
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data.get("requires_2fa") is True

    def test_2fa_enabled_with_correct_code_returns_tokens(self) -> None:
        """2FA включена, верный totp_code → JWT-ответ."""
        user = _make_user(account_type=UserProfile.AccountType.CUSTOMER, two_factor_enabled=True)
        TOTPDevice.objects.create(user=user, name="test", confirmed=True)

        with patch.object(TOTPDevice, "verify_token", return_value=True):
            response = APIClient().post(
                LOGIN_URL,
                {**_login_payload(user), "totp_code": "123456"},
            )

        assert response.status_code == status.HTTP_200_OK
        assert "access" in response.data
        assert response.data.get("requires_2fa") is not True

    def test_invalid_credentials_returns_400(self) -> None:
        """Неверный пароль → 400."""
        user = _make_user()
        response = APIClient().post(LOGIN_URL, {"email": user.email, "password": "wrong"})
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_regression_no_session_created_when_requires_2fa(self) -> None:
        """
        Regression: при requires_2fa=true сессия НЕ создаётся.
        Пользователь с 2FA без totp_code не должен быть аутентифицирован.
        Проверяем, что /auth/user/ возвращает 401 после такого логин-запроса.
        """
        from django.test import Client as DjangoClient

        user = _make_user(account_type=UserProfile.AccountType.CUSTOMER, two_factor_enabled=True)
        TOTPDevice.objects.create(user=user, name="test", confirmed=True)

        django_client = DjangoClient()
        login_resp = django_client.post(
            LOGIN_URL,
            data={"email": user.email, "password": "password123"},
            content_type="application/json",
        )

        assert login_resp.status_code == status.HTTP_200_OK
        assert login_resp.json().get("requires_2fa") is True

        me_resp = django_client.get("/api/v1/me/")
        assert me_resp.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ), f"После login без TOTP пользователь не должен иметь доступ к /api/v1/me/, но получен {me_resp.status_code}"

    def test_regression_no_session_for_b2b_without_2fa_setup(self) -> None:
        """
        Regression: B2B без 2FA setup — сессия НЕ создаётся.
        Проверяем, что после ответа requires_2fa_setup /api/v1/me/ недоступен.
        """
        from django.test import Client as DjangoClient

        user = _make_user(account_type=UserProfile.AccountType.B2B, two_factor_enabled=False)

        django_client = DjangoClient()
        login_resp = django_client.post(
            LOGIN_URL,
            data={"email": user.email, "password": "password123"},
            content_type="application/json",
        )

        assert login_resp.status_code == status.HTTP_200_OK
        assert login_resp.json().get("requires_2fa_setup") is True

        me_resp = django_client.get("/api/v1/me/")
        assert me_resp.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ), f"B2B без 2FA setup не должен иметь доступ к /api/v1/me/, но получен {me_resp.status_code}"


@pytest.mark.django_db
class TestOrganizationInnKppValidators:
    """Валидаторы ИНН и КПП в Organization модели/API."""

    def _staff_client(self) -> APIClient:
        employee = UserFactory(is_active=True, is_staff=True)
        client = APIClient()
        client.force_authenticate(user=employee)
        return client

    def _org_data(self, **kwargs) -> dict:
        base = {
            "name": "ООО Тест",
            "inn": "1234567890",
            "legal_address": "Москва, ул. Ленина, 1",
            "contact_person": "Иванов",
            "contact_email": "test@org.ru",
        }
        base.update(kwargs)
        return base

    def test_valid_inn_10_digits(self) -> None:
        """ИНН 10 цифр (юрлицо) — валиден → 201."""
        resp = self._staff_client().post("/api/v1/organizations/", self._org_data(inn="1234567890"))
        assert resp.status_code == status.HTTP_201_CREATED

    def test_valid_inn_12_digits(self) -> None:
        """ИНН 12 цифр (ИП) — валиден → 201."""
        resp = self._staff_client().post("/api/v1/organizations/", self._org_data(inn="123456789012"))
        assert resp.status_code == status.HTTP_201_CREATED

    def test_invalid_inn_letters(self) -> None:
        """ИНН с буквами → 400."""
        resp = self._staff_client().post("/api/v1/organizations/", self._org_data(inn="ABCDEFGHIJ"))
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_invalid_inn_11_digits(self) -> None:
        """ИНН 11 цифр (не 10 и не 12) → 400."""
        resp = self._staff_client().post("/api/v1/organizations/", self._org_data(inn="12345678901"))
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_valid_kpp_9_digits(self) -> None:
        """КПП 9 цифр — валиден → 201."""
        resp = self._staff_client().post(
            "/api/v1/organizations/",
            self._org_data(inn="2345678901", kpp="123456789"),
        )
        assert resp.status_code == status.HTTP_201_CREATED

    def test_valid_kpp_empty(self) -> None:
        """КПП пустой → 201 (blank=True)."""
        resp = self._staff_client().post(
            "/api/v1/organizations/",
            self._org_data(inn="3456789012", kpp=""),
        )
        assert resp.status_code == status.HTTP_201_CREATED

    def test_invalid_kpp_letters(self) -> None:
        """КПП с буквами → 400."""
        resp = self._staff_client().post(
            "/api/v1/organizations/",
            self._org_data(inn="4567890123", kpp="ABC123DEF"),
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestParseIp:
    """Тесты _parse_ip из network/auth_2fa.py (строки 46-47)."""

    def test_invalid_ip_returns_none(self) -> None:
        """Невалидный IP-адрес → None (ветка except ValueError)."""
        from network.auth_2fa import _parse_ip

        assert _parse_ip("not.an.ip") is None

    def test_valid_ip_returns_string(self) -> None:
        """Валидный IPv4 → нормализованная строка."""
        from network.auth_2fa import _parse_ip

        assert _parse_ip("192.168.1.1") == "192.168.1.1"


@pytest.mark.django_db
class TestTwoFactorLoginUserWithoutProfile:
    """Ветка except AttributeError в TwoFactorLoginView (строки 186-188)."""

    def test_user_without_profile_gets_tokens(self) -> None:
        """Пользователь без UserProfile логинится без 2FA и получает токены."""
        user = UserFactory(is_active=True)
        user.set_password("password123")
        user.save()

        user.profile.delete()  # type: ignore[attr-defined]
        fresh_user = User.objects.get(pk=user.pk)

        assert not hasattr(fresh_user, "_profile_cache")

        response = APIClient().post(
            LOGIN_URL,
            {"email": fresh_user.email, "password": "password123"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert "access" in response.data
        assert "refresh" in response.data


@pytest.mark.django_db
class TestLoginCsrfRegression:
    """
    Regression: POST /auth/login/ должен работать, даже если в браузере уже
    есть активная Django-сессия (например, открытая вкладка /admin/).

    До фикса: SessionAuthentication видела sessionid и требовала CSRF-токен
    для небезопасного метода → 403 «CSRF Failed: CSRF token missing».

    После фикса: TwoFactorLoginView.authentication_classes = [JWTAuthentication]
    — SessionAuthentication не активна, CSRF-проверки нет.
    """

    def test_login_works_with_active_admin_session(self) -> None:
        """Логин по email/password проходит даже при наличии активной admin-сессии."""
        admin = User.objects.create_superuser(
            username="csrf_admin",
            email="csrf_admin@example.com",
            password="adminpass123",
        )
        user = _make_user(account_type=UserProfile.AccountType.CUSTOMER)

        client = APIClient(enforce_csrf_checks=True)
        client.force_login(admin)

        response = client.post(LOGIN_URL, _login_payload(user))

        assert response.status_code == status.HTTP_200_OK, response.data
        assert "access" in response.data
        assert "refresh" in response.data

    def test_login_works_without_csrf_token_in_clean_browser(self) -> None:
        """Без CSRF-токена и без сессии login отдаёт обычный JWT-ответ."""
        user = _make_user(account_type=UserProfile.AccountType.CUSTOMER)
        client = APIClient(enforce_csrf_checks=True)

        response = client.post(LOGIN_URL, _login_payload(user))

        assert response.status_code == status.HTTP_200_OK, response.data
        assert "access" in response.data
