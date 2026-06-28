"""
Logout с отзывом refresh-токена (JWT Blacklist).

При вызове POST /auth/logout/ клиент передаёт refresh-токен в теле запроса.
Токен помещается в blacklist — повторное использование станет невозможным.
Дополнительно завершается Django-сессия (если использовалась).
Требует: rest_framework_simplejwt.token_blacklist в INSTALLED_APPS.

PasswordChangeRevokeTokensView — переопределяет /auth/password/change/,
после успешной смены пароля отзывает все outstanding refresh-токены пользователя,
чтобы украденный токен не мог использоваться после смены пароля.
"""

from __future__ import annotations

import logging

from allauth.account.utils import url_str_to_user_pk
from dj_rest_auth.views import PasswordChangeView, PasswordResetConfirmView
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth import logout as django_logout
from django.core.mail import send_mail
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import permissions, serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

_logger = logging.getLogger(__name__)


class LogoutRequestSerializer(serializers.Serializer):
    """Входные данные для logout — refresh-токен."""

    refresh = serializers.CharField(help_text="JWT refresh-токен для помещения в blacklist.")


class LogoutView(APIView):
    """
    POST /auth/logout/

    Тело запроса: {"refresh": "<refresh_token>"}
    Помещает переданный refresh-токен в blacklist и завершает Django-сессию.
    Токен должен принадлежать текущему аутентифицированному пользователю.
    Возвращает 205 Reset Content при успехе.
    """

    permission_classes = [permissions.IsAuthenticated]
    # JWT-only: исключает CSRF-403 от случайной /admin/-сессии.
    authentication_classes = [JWTAuthentication]

    @extend_schema(
        summary="Выход из системы",
        description=(
            "Помещает переданный JWT refresh-токен в blacklist, после чего он не может использоваться "
            "для получения новых access-токенов. "
            "Также завершает Django-сессию, если она существует. "
            "Токен должен принадлежать текущему аутентифицированному пользователю."
        ),
        request=LogoutRequestSerializer,
        responses={
            status.HTTP_205_RESET_CONTENT: OpenApiResponse(description="Успешный выход из системы."),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(
                description="Недействительный или отсутствующий refresh-токен."
            ),
        },
    )
    def post(self, request: Request) -> Response:
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response(
                {"detail": "Поле 'refresh' обязательно."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            token = RefreshToken(refresh_token)
            token_user_id = token.get("user_id")
            if str(token_user_id) != str(request.user.id):
                return Response(
                    {"detail": "Токен не принадлежит текущему пользователю."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            token.blacklist()
        except TokenError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        django_logout(request)
        return Response(status=status.HTTP_205_RESET_CONTENT)


def _revoke_all_tokens_for_user(user) -> None:
    """Помещает все outstanding refresh-токены пользователя в blacklist."""
    outstanding = OutstandingToken.objects.filter(user=user)
    for token in outstanding:
        BlacklistedToken.objects.get_or_create(token=token)


def send_password_change_alert(user, *, ip_address: str | None = None) -> None:
    """Отправляет пользователю email-уведомление о смене пароля и завершении всех сессий.

    Args:
        user: Объект пользователя Django.
        ip_address: IP-адрес запроса, инициировавшего смену пароля (если доступен).

    При отсутствии email у пользователя функция завершается без действий.
    Ошибки отправки логируются и не пробрасываются, чтобы не прерывать основной поток.
    """
    email = getattr(user, "email", None)
    if not email:
        return

    import datetime  # noqa: PLC0415

    now_utc = timezone.now().astimezone(datetime.timezone.utc)
    timestamp = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")
    ip_line = f"  IP-адрес запроса: {ip_address}\n" if ip_address else ""

    site_url = getattr(settings, "SITE_URL", "").rstrip("/")
    reset_url = f"{site_url}/auth/password/reset/" if site_url else "/auth/password/reset/"
    not_you_line = (
        f"Если вы НЕ меняли пароль — немедленно сбросьте его по ссылке:\n"
        f"  {reset_url}\n"
        f"и свяжитесь с поддержкой для блокировки подозрительного доступа.\n"
    )

    subject = "Безопасность аккаунта: пароль изменён, все сессии завершены"
    message = (
        f"Здравствуйте{', ' + user.first_name if getattr(user, 'first_name', '') else ''}!\n\n"
        f"Пароль вашего аккаунта был изменён, и все активные сессии на других устройствах "
        f"были завершены в целях безопасности.\n\n"
        f"Детали события:\n"
        f"  Время: {timestamp}\n"
        f"{ip_line}"
        f"\nЕсли это были вы — никаких дополнительных действий не требуется.\n\n"
        f"{not_you_line}"
        f"\nС уважением,\nСлужба безопасности"
    )

    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@example.com")
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=from_email,
            recipient_list=[email],
            fail_silently=False,
        )
        _logger.info(
            "Password change security alert sent to user %s (ip=%s)",
            user.pk,
            ip_address or "unknown",
        )
    except Exception:
        _logger.exception(
            "Failed to send password change security alert to user %s",
            user.pk,
        )


User = get_user_model()


class PasswordChangeRevokeTokensView(PasswordChangeView):
    """
    POST /auth/password/change/

    Переопределяет стандартный dj-rest-auth PasswordChangeView.
    После успешной смены пароля отзывает все outstanding JWT refresh-токены
    пользователя, чтобы ранее выданные токены стали недействительными.
    """

    # JWT-only: исключает CSRF-403 от случайной /admin/-сессии.
    authentication_classes = [JWTAuthentication]

    @extend_schema(
        summary="Смена пароля (отзывает все токены)",
        description=(
            "Изменяет пароль пользователя. "
            "При успехе все outstanding JWT refresh-токены пользователя помещаются в blacklist, "
            "чтобы украденные токены не могли использоваться после смены пароля. "
            "Пользователю отправляется email-уведомление о безопасности с временной меткой и IP-адресом запроса."
        ),
    )
    def post(self, request: Request, *args, **kwargs) -> Response:
        from network.auth_2fa import _get_client_ip  # noqa: PLC0415

        response = super().post(request, *args, **kwargs)
        if response.status_code == status.HTTP_200_OK:
            _revoke_all_tokens_for_user(request.user)
            send_password_change_alert(request.user, ip_address=_get_client_ip(request))
        return response


class PasswordResetConfirmRevokeTokensView(PasswordResetConfirmView):
    """
    POST /auth/password/reset/confirm/

    Переопределяет стандартный dj-rest-auth PasswordResetConfirmView.
    После успешного сброса пароля отзывает все outstanding JWT refresh-токены
    пользователя, которому принадлежит uid в запросе.

    Это закрывает путь, при котором украденный refresh-токен остаётся
    действительным после сброса пароля через email-ссылку или
    через Django Admin.

    Публичный endpoint: оставляем только JWTAuthentication, чтобы случайная
    Django-сессия (например, открытая /admin/) не триггерила CSRF-проверку
    SessionAuthentication → 403.
    """

    authentication_classes = [JWTAuthentication]

    @extend_schema(
        summary="Подтверждение сброса пароля (отзывает все токены)",
        description=(
            "Завершает процесс сброса пароля, используя uid и токен из ссылки в письме. "
            "При успехе все outstanding JWT refresh-токены пользователя помещаются в blacklist."
        ),
    )
    def post(self, request: Request, *args, **kwargs) -> Response:
        from network.auth_2fa import _get_client_ip  # noqa: PLC0415

        response = super().post(request, *args, **kwargs)
        if response.status_code == status.HTTP_200_OK:
            uid_str = request.data.get("uid", "")
            try:
                pk = url_str_to_user_pk(uid_str)
                user = User.objects.get(pk=pk)
                _revoke_all_tokens_for_user(user)
                send_password_change_alert(user, ip_address=_get_client_ip(request))
            except Exception:
                pass
        return response
