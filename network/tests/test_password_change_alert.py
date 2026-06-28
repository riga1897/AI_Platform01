"""
Тесты security alert email при смене пароля и отзыве токенов.

Проверяет:
- send_password_change_alert отправляет письмо с нужными данными
- Письмо содержит IP-адрес (если передан) или обходится без него
- Пользователь без email не вызывает send_mail
- Ошибка send_mail логируется и не пробрасывается
- PasswordChangeRevokeTokensView отправляет alert после успешной смены пароля
- PasswordChangeRevokeTokensView не отправляет alert при неверных данных
"""

from __future__ import annotations

from unittest.mock import MagicMock, call, patch

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from network.auth_logout import send_password_change_alert
from network.models import UserProfile
from network.tests.factories import UserFactory

User = get_user_model()

PASSWORD_CHANGE_URL = "/auth/password/change/"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_customer(password: str = "OldPass123!") -> User:
    user = UserFactory(is_active=True)
    user.set_password(password)
    user.save()
    profile = user.profile
    profile.account_type = UserProfile.AccountType.CUSTOMER
    profile.two_factor_enabled = False
    profile.save()
    return user


def _get_auth_client(user, password: str = "OldPass123!") -> APIClient:
    client = APIClient()
    resp = client.post("/auth/login/", {"email": user.email, "password": password})
    assert resp.status_code == status.HTTP_200_OK, resp.data
    access = resp.data["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client


# ---------------------------------------------------------------------------
# Unit tests for send_password_change_alert
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestSendPasswordChangeAlert:
    """Юнит-тесты функции send_password_change_alert."""

    def test_sends_email_to_user(self) -> None:
        """Письмо отправляется на email пользователя."""
        user = _make_customer()

        with patch("network.auth_logout.send_mail") as mock_send:
            send_password_change_alert(user)

        mock_send.assert_called_once()
        args, kwargs = mock_send.call_args
        recipient_list = kwargs.get("recipient_list") or args[3]
        assert user.email in recipient_list

    def test_email_subject_contains_security_keyword(self) -> None:
        """Тема письма содержит слово о безопасности."""
        user = _make_customer()

        with patch("network.auth_logout.send_mail") as mock_send:
            send_password_change_alert(user)

        subject = mock_send.call_args.kwargs.get("subject") or mock_send.call_args.args[0]
        assert "безопасность" in subject.lower() or "пароль" in subject.lower()

    def test_email_body_contains_ip(self) -> None:
        """Тело письма содержит IP-адрес, если он передан."""
        user = _make_customer()
        test_ip = "192.168.1.42"

        with patch("network.auth_logout.send_mail") as mock_send:
            send_password_change_alert(user, ip_address=test_ip)

        message = mock_send.call_args.kwargs.get("message") or mock_send.call_args.args[1]
        assert test_ip in message

    def test_email_body_without_ip(self) -> None:
        """Тело письма корректно формируется без IP-адреса."""
        user = _make_customer()

        with patch("network.auth_logout.send_mail") as mock_send:
            send_password_change_alert(user, ip_address=None)

        message = mock_send.call_args.kwargs.get("message") or mock_send.call_args.args[1]
        assert "IP-адрес" not in message

    def test_email_body_contains_timestamp(self) -> None:
        """Тело письма содержит дату/время события."""
        user = _make_customer()
        now = timezone.now()
        date_str = now.strftime("%Y-%m-%d")

        with patch("network.auth_logout.send_mail") as mock_send:
            with patch("network.auth_logout.timezone") as mock_tz:
                mock_tz.now.return_value = now
                send_password_change_alert(user)

        message = mock_send.call_args.kwargs.get("message") or mock_send.call_args.args[1]
        assert date_str in message

    def test_no_email_sent_when_user_has_no_email(self) -> None:
        """Если у пользователя нет email, send_mail не вызывается."""
        user = _make_customer()
        user.email = ""
        user.save()

        with patch("network.auth_logout.send_mail") as mock_send:
            send_password_change_alert(user)

        mock_send.assert_not_called()

    def test_send_mail_error_is_swallowed(self) -> None:
        """Ошибка send_mail не пробрасывается наружу."""
        user = _make_customer()

        with patch("network.auth_logout.send_mail", side_effect=Exception("SMTP error")):
            send_password_change_alert(user)

    def test_send_mail_error_is_logged(self) -> None:
        """Ошибка send_mail логируется через _logger.exception."""
        user = _make_customer()

        with patch("network.auth_logout.send_mail", side_effect=Exception("SMTP down")):
            with patch("network.auth_logout._logger") as mock_logger:
                send_password_change_alert(user)

        mock_logger.exception.assert_called_once()

    def test_success_is_logged(self) -> None:
        """Успешная отправка логируется через _logger.info."""
        user = _make_customer()

        with patch("network.auth_logout.send_mail"):
            with patch("network.auth_logout._logger") as mock_logger:
                send_password_change_alert(user, ip_address="10.0.0.1")

        mock_logger.info.assert_called_once()
        log_msg = mock_logger.info.call_args.args[0]
        assert "alert" in log_msg.lower() or "sent" in log_msg.lower()


# ---------------------------------------------------------------------------
# Integration tests: PasswordChangeRevokeTokensView
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPasswordChangeViewAlert:
    """Интеграционные тесты: alert при смене пароля через API."""

    def test_alert_sent_on_successful_password_change(self) -> None:
        """После успешной смены пароля вызывается send_password_change_alert."""
        user = _make_customer("OldPass123!")
        client = _get_auth_client(user, "OldPass123!")

        with patch("network.auth_logout.send_password_change_alert") as mock_alert:
            resp = client.post(
                PASSWORD_CHANGE_URL,
                {
                    "old_password": "OldPass123!",
                    "new_password1": "NewPass456!",
                    "new_password2": "NewPass456!",
                },
            )

        assert resp.status_code == status.HTTP_200_OK
        mock_alert.assert_called_once()
        call_kwargs = mock_alert.call_args
        called_user = call_kwargs.args[0] if call_kwargs.args else call_kwargs.kwargs.get("user")
        assert called_user.pk == user.pk

    def test_alert_not_sent_on_mismatched_new_passwords_v2(self) -> None:
        """При несовпадении новых паролей (вариант 2) alert не отправляется."""
        user = _make_customer("OldPass123!")
        client = _get_auth_client(user, "OldPass123!")

        with patch("network.auth_logout.send_password_change_alert") as mock_alert:
            resp = client.post(
                PASSWORD_CHANGE_URL,
                {
                    "old_password": "OldPass123!",
                    "new_password1": "NewPass456!",
                    "new_password2": "TotallyDifferent789!",
                },
            )

        assert resp.status_code != status.HTTP_200_OK
        mock_alert.assert_not_called()

    def test_alert_not_sent_on_mismatched_passwords(self) -> None:
        """При несовпадении новых паролей alert не отправляется."""
        user = _make_customer("OldPass123!")
        client = _get_auth_client(user, "OldPass123!")

        with patch("network.auth_logout.send_password_change_alert") as mock_alert:
            resp = client.post(
                PASSWORD_CHANGE_URL,
                {
                    "old_password": "OldPass123!",
                    "new_password1": "NewPass456!",
                    "new_password2": "DifferentPass789!",
                },
            )

        assert resp.status_code != status.HTTP_200_OK
        mock_alert.assert_not_called()

    def test_alert_contains_ip_from_request(self) -> None:
        """IP-адрес из запроса передаётся в send_password_change_alert."""
        user = _make_customer("OldPass123!")
        client = _get_auth_client(user, "OldPass123!")

        with patch("network.auth_logout.send_password_change_alert") as mock_alert:
            resp = client.post(
                PASSWORD_CHANGE_URL,
                {
                    "old_password": "OldPass123!",
                    "new_password1": "NewPass456!",
                    "new_password2": "NewPass456!",
                },
                REMOTE_ADDR="203.0.113.10",
            )

        assert resp.status_code == status.HTTP_200_OK
        mock_alert.assert_called_once()
        ip_kwarg = mock_alert.call_args.kwargs.get("ip_address")
        assert ip_kwarg == "203.0.113.10"

    def test_tokens_revoked_before_alert_sent(self) -> None:
        """Токены отзываются до отправки alert (alert всегда последний)."""
        user = _make_customer("OldPass123!")
        RefreshToken.for_user(user)
        client = _get_auth_client(user, "OldPass123!")

        call_order: list[str] = []

        original_revoke = __import__(
            "network.auth_logout", fromlist=["_revoke_all_tokens_for_user"]
        )._revoke_all_tokens_for_user

        def mock_revoke(u):
            call_order.append("revoke")
            original_revoke(u)

        def mock_alert(u, *, ip_address=None):
            call_order.append("alert")

        with (
            patch("network.auth_logout._revoke_all_tokens_for_user", side_effect=mock_revoke),
            patch("network.auth_logout.send_password_change_alert", side_effect=mock_alert),
        ):
            resp = client.post(
                PASSWORD_CHANGE_URL,
                {
                    "old_password": "OldPass123!",
                    "new_password1": "NewPass456!",
                    "new_password2": "NewPass456!",
                },
            )

        assert resp.status_code == status.HTTP_200_OK
        # The signal (revoke_tokens_on_password_change) also calls _revoke_all_tokens_for_user
        # when the User is saved, so there may be multiple 'revoke' entries. The important
        # contract is: at least one revoke happened AND the alert was sent last.
        assert "revoke" in call_order
        assert "alert" in call_order
        assert call_order[-1] == "alert"

    def test_alert_not_sent_when_unauthenticated(self) -> None:
        """Неаутентифицированный запрос не приводит к отправке alert."""
        with patch("network.auth_logout.send_password_change_alert") as mock_alert:
            client = APIClient()
            resp = client.post(
                PASSWORD_CHANGE_URL,
                {
                    "old_password": "OldPass123!",
                    "new_password1": "NewPass456!",
                    "new_password2": "NewPass456!",
                },
            )

        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        mock_alert.assert_not_called()
