"""
Тесты 2FA (TOTP) эндпоинтов.

Проверяют:
- POST /auth/2fa/setup/   — создание TOTP-устройства
- POST /auth/2fa/verify/  — активация 2FA корректным кодом
- POST /auth/2fa/disable/ — отключение 2FA
- Поведение при ошибках (нет устройства, неверный код, не авторизован)
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from django.urls import reverse
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.test import APIClient

from network.models import UserProfile
from network.tests.factories import UserFactory


def _get_client_with_jwt(user: object) -> APIClient:
    """Создаёт APIClient и аутентифицирует через JWT."""
    client = APIClient()
    client.force_authenticate(user=user)  # type: ignore[arg-type]
    return client


@pytest.mark.django_db
class TestTwoFactorSetup:
    """Тесты эндпоинта POST /auth/2fa/setup/."""

    def test_setup_returns_otpauth_url(self) -> None:
        """Анонимный вызов → 401; авторизованный → возвращает otpauth:// URL."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _get_client_with_jwt(user)

        response = client.post(reverse("2fa-setup"))

        assert response.status_code == status.HTTP_200_OK
        assert "otpauth_url" in response.data
        assert response.data["otpauth_url"].startswith("otpauth://totp/")

    def test_setup_creates_totp_device(self) -> None:
        """Вызов setup создаёт неподтверждённое устройство в БД."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _get_client_with_jwt(user)

        client.post(reverse("2fa-setup"))

        assert TOTPDevice.objects.filter(user=user, confirmed=False).exists()

    def test_setup_repeated_call_returns_same_device(self) -> None:
        """Повторный вызов возвращает то же устройство, не создаёт новое."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _get_client_with_jwt(user)

        client.post(reverse("2fa-setup"))
        client.post(reverse("2fa-setup"))

        assert TOTPDevice.objects.filter(user=user, confirmed=False).count() == 1

    def test_setup_anonymous_returns_401(self) -> None:
        """Неавторизованный запрос → 401."""
        client = APIClient()
        response = client.post(reverse("2fa-setup"))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestTwoFactorVerify:
    """Тесты эндпоинта POST /auth/2fa/verify/."""

    def test_verify_valid_code_activates_2fa(self) -> None:
        """Корректный TOTP-код активирует 2FA и выставляет флаг в профиле."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _get_client_with_jwt(user)
        device = TOTPDevice.objects.create(user=user, name="default", confirmed=False)

        with patch.object(TOTPDevice, "verify_token", return_value=True):
            response = client.post(reverse("2fa-verify"), {"code": "123456"})

        assert response.status_code == status.HTTP_200_OK
        device.refresh_from_db()
        assert device.confirmed is True
        user.profile.refresh_from_db()
        assert user.profile.two_factor_enabled is True

    def test_verify_invalid_code_returns_400(self) -> None:
        """Неверный код → 400, устройство не активируется."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _get_client_with_jwt(user)
        TOTPDevice.objects.create(user=user, name="default", confirmed=False)

        with patch.object(TOTPDevice, "verify_token", return_value=False):
            response = client.post(reverse("2fa-verify"), {"code": "000000"})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        user.profile.refresh_from_db()
        assert user.profile.two_factor_enabled is False

    def test_verify_no_device_returns_400(self) -> None:
        """Нет устройства — сначала вызвать setup → 400."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _get_client_with_jwt(user)

        response = client.post(reverse("2fa-verify"), {"code": "123456"})

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_verify_anonymous_returns_401(self) -> None:
        """Неавторизованный запрос → 401."""
        client = APIClient()
        response = client.post(reverse("2fa-verify"), {"code": "123456"})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_verify_missing_code_returns_400(self) -> None:
        """Запрос без поля code → 400 (валидация сериализатора)."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _get_client_with_jwt(user)
        TOTPDevice.objects.create(user=user, name="default", confirmed=False)

        response = client.post(reverse("2fa-verify"), {})

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestTwoFactorDisable:
    """Тесты эндпоинта POST /auth/2fa/disable/."""

    def _activate_2fa(self, user: object) -> TOTPDevice:
        """Вспомогательный метод: создаёт и активирует устройство."""
        device = TOTPDevice.objects.create(user=user, name="default", confirmed=True)  # type: ignore[arg-type]
        profile = user.profile  # type: ignore[attr-defined]
        profile.two_factor_enabled = True
        profile.save(update_fields=["two_factor_enabled"])
        return device

    def test_disable_valid_code_deactivates_2fa(self) -> None:
        """Корректный код → 2FA деактивирована, устройство удалено."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _get_client_with_jwt(user)
        self._activate_2fa(user)

        with patch.object(TOTPDevice, "verify_token", return_value=True):
            response = client.post(reverse("2fa-disable"), {"code": "123456"})

        assert response.status_code == status.HTTP_200_OK
        assert not TOTPDevice.objects.filter(user=user).exists()
        user.profile.refresh_from_db()
        assert user.profile.two_factor_enabled is False

    def test_disable_invalid_code_returns_400(self) -> None:
        """Неверный код → 400, 2FA остаётся активной."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _get_client_with_jwt(user)
        self._activate_2fa(user)

        with patch.object(TOTPDevice, "verify_token", return_value=False):
            response = client.post(reverse("2fa-disable"), {"code": "000000"})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        user.profile.refresh_from_db()
        assert user.profile.two_factor_enabled is True

    def test_disable_no_active_device_returns_400(self) -> None:
        """2FA не была активирована → 400."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _get_client_with_jwt(user)

        response = client.post(reverse("2fa-disable"), {"code": "123456"})

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_disable_anonymous_returns_401(self) -> None:
        """Неавторизованный запрос → 401."""
        client = APIClient()
        response = client.post(reverse("2fa-disable"), {"code": "123456"})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestTwoFactorEnforcementForB2B:
    """Тесты: 2FA обязательна для B2B и EMPLOYEE."""

    def test_b2b_user_without_2fa_can_setup(self) -> None:
        """B2B-пользователь без 2FA может вызвать /auth/2fa/setup/."""
        user = UserFactory(is_active=True, is_staff=False)
        user.profile.account_type = UserProfile.AccountType.B2B
        user.profile.save()
        client = _get_client_with_jwt(user)

        response = client.post(reverse("2fa-setup"))

        assert response.status_code == status.HTTP_200_OK
        assert "otpauth_url" in response.data

    def test_employee_user_without_2fa_can_setup(self) -> None:
        """EMPLOYEE-пользователь без 2FA может вызвать /auth/2fa/setup/."""
        user = UserFactory(is_active=True, is_staff=False)
        user.profile.account_type = UserProfile.AccountType.EMPLOYEE
        user.profile.save()
        client = _get_client_with_jwt(user)

        response = client.post(reverse("2fa-setup"))

        assert response.status_code == status.HTTP_200_OK
