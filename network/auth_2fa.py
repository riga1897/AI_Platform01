"""
2FA (TOTP) API-эндпоинты для приложения network.

Обеспечивает настройку, управление и проверку двухфакторной аутентификации
через TOTP (RFC 6238) с помощью библиотеки django-otp.

Эндпоинты:
- POST /auth/login/        — переопределённый login с 2FA-challenge (TwoFactorLoginView)
- POST /auth/2fa/setup/    — генерирует TOTP-секрет, возвращает otpauth:// URI
- POST /auth/2fa/verify/   — проверяет код и активирует 2FA в профиле
- POST /auth/2fa/disable/  — отключает 2FA (требует текущий TOTP-код)

2FA LOGIN FLOW:
- Пользователь с two_factor_enabled=True ОБЯЗАН предоставить totp_code вместе с credentials.
- Без totp_code → 200 + {"requires_2fa": true, "access": null, "refresh": null}.
- С неверным totp_code → 400.
- С верным totp_code → стандартный JWT-ответ.
- Пользователи без 2FA → стандартный JWT-ответ (totp_code игнорируется).
"""

from __future__ import annotations

import ipaddress

from dj_rest_auth.views import LoginView
from django.conf import settings
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from network.auth_throttles import LoginRateThrottle, TwoFARateThrottle  # brute-force protection

_B2B_EMPLOYEE_TYPES = ("B2B", "EMPLOYEE")


def _parse_ip(value: str) -> str | None:
    """Возвращает нормализованное строковое представление IP или None, если адрес невалиден."""
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def _get_client_ip(request) -> str | None:
    """
    Возвращает IP-адрес клиента.

    Приоритет:
    1. Первый IP из X-Forwarded-For (если он валиден по RFC 791/4291).
    2. REMOTE_ADDR (если он валиден).
    3. None — если оба источника отсутствуют или невалидны.

    X-Forwarded-For берётся как «подсказка» первого hop'а; заголовок не верифицируется
    на уровне прокси, поэтому значение проходит синтаксическую проверку через
    стандартный модуль ipaddress. Malformed/overlong значения откатываются к REMOTE_ADDR.
    """
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if x_forwarded_for:
        candidate = x_forwarded_for.split(",")[0]
        ip = _parse_ip(candidate)
        if ip is not None:
            return ip

    remote_addr = request.META.get("REMOTE_ADDR", "")
    return _parse_ip(remote_addr) if remote_addr else None


def _get_user_agent(request) -> str:
    """Возвращает User-Agent запроса."""
    return request.META.get("HTTP_USER_AGENT", "")  # type: ignore[no-any-return]


def _enforce_session_limit(user) -> None:
    """
    Блэклистит старейшие refresh-токены пользователя, если активных сессий > MAX_ACTIVE_SESSIONS.

    Активная сессия = OutstandingToken, который:
    - ещё не истёк (expires_at > now),
    - не находится в BlacklistedToken.

    Токены сортируются по created_at (oldest first), лишние блэклистируются.
    Истёкшие токены в подсчёт не входят — они уже недействительны.
    """
    max_sessions: int = getattr(settings, "MAX_ACTIVE_SESSIONS", 5)
    now = timezone.now()

    active_tokens = (
        OutstandingToken.objects.filter(user=user, expires_at__gt=now)
        .exclude(blacklistedtoken__isnull=False)
        .order_by("created_at")
    )

    overflow = active_tokens.count() - max_sessions
    if overflow > 0:
        for token in active_tokens[:overflow]:
            BlacklistedToken.objects.get_or_create(token=token)


def _resolve_user_from_request(request):
    """
    Возвращает объект User по email из тела запроса, если такой пользователь существует.

    Используется при провальных попытках входа: если email указан и соответствует
    реальному аккаунту, запись аудита привязывается к нему для облегчения анализа.
    HTTP-ответ при этом не меняется — информация об существовании аккаунта не раскрывается.
    """
    from django.contrib.auth import get_user_model

    User = get_user_model()  # noqa: N806
    email = (request.data or {}).get("email", "")
    if not email:
        return None
    try:
        return User.objects.get(email=email)
    except (User.DoesNotExist, User.MultipleObjectsReturned):
        return None


def _record_audit(request, user, success: bool, failure_reason: str = "") -> None:
    """Записывает попытку входа в LoginAudit."""
    from network.models import LoginAudit

    LoginAudit.objects.create(
        user=user,
        ip_address=_get_client_ip(request),
        user_agent=_get_user_agent(request),
        success=success,
        failure_reason=failure_reason,
    )


class TwoFactorLoginView(LoginView):
    """
    POST /auth/login/  (переопределяет стандартный dj-rest-auth LoginView)

    Логика 2FA-challenge выполняется ДО `self.login()` (т.е. до создания сессии и выдачи JWT),
    чтобы исключить bypass через сессионный логин (SESSION_LOGIN=True).

    Порядок проверок:
    1. Credentials (email + password) — стандартная сериализатор-валидация.
    2. B2B/EMPLOYEE без two_factor_enabled → требует настройки 2FA
       (200 + {requires_2fa_setup: true}, без JWT/сессии).
    3. Пользователь с two_factor_enabled=True:
       a) Без totp_code → 200 + {requires_2fa: true}, без JWT/сессии.
       b) С неверным totp_code → 400, без JWT/сессии.
       c) С верным totp_code → JWT-ответ + сессия.
    4. CUSTOMER без 2FA → стандартный JWT-ответ.

    Дополнительно:
    - Каждая попытка входа (успех/отказ) пишется в LoginAudit.
    - После успешного входа старейшие refresh-токены блэклистируются,
      если их количество превышает MAX_ACTIVE_SESSIONS.
    - Запросы лимитируются scope "login" (env: THROTTLE_LOGIN, по умолчанию 30/hour).
    """

    throttle_classes = [LoginRateThrottle]
    # Публичный endpoint: используем только JWT, чтобы случайная Django-сессия
    # (например, открытая вкладка /admin/) не активировала SessionAuthentication
    # с обязательной CSRF-проверкой → 403 «CSRF Failed: CSRF token missing».
    authentication_classes = [JWTAuthentication]

    def post(self, request, *args, **kwargs):  # type: ignore[override]
        self.request = request
        self.serializer = self.get_serializer(
            data=request.data,
            context={"request": request},
        )

        if not self.serializer.is_valid():
            _record_audit(
                request,
                user=_resolve_user_from_request(request),
                success=False,
                failure_reason="invalid_credentials",
            )
            raise serializers.ValidationError(self.serializer.errors)

        user = self.serializer.validated_data["user"]

        try:
            profile = user.profile  # type: ignore[union-attr]
            account_type: str = profile.account_type
            two_factor_enabled: bool = bool(profile.two_factor_enabled)
        except AttributeError:
            account_type = ""
            two_factor_enabled = False

        requires_2fa_enforcement = account_type in _B2B_EMPLOYEE_TYPES

        if requires_2fa_enforcement and not two_factor_enabled:
            _record_audit(request, user=user, success=False, failure_reason="2fa_setup_required")
            return Response(
                {
                    "requires_2fa_setup": True,
                    "access": None,
                    "refresh": None,
                    "detail": (
                        "Двухфакторная аутентификация обязательна для B2B-клиентов и сотрудников. "
                        "Настройте 2FA: POST /auth/2fa/setup/"
                    ),
                },
                status=status.HTTP_200_OK,
            )

        if two_factor_enabled:
            totp_code: str = request.data.get("totp_code", "").strip()
            if not totp_code:
                _record_audit(request, user=user, success=False, failure_reason="totp_code_missing")
                return Response(
                    {
                        "requires_2fa": True,
                        "access": None,
                        "refresh": None,
                        "detail": "Введите код из приложения аутентификации (поле totp_code).",
                    },
                    status=status.HTTP_200_OK,
                )
            device = TOTPDevice.objects.filter(user=user, confirmed=True).first()
            if device is None or not device.verify_token(totp_code):
                _record_audit(request, user=user, success=False, failure_reason="invalid_totp")
                return Response(
                    {
                        "requires_2fa": True,
                        "detail": "Неверный TOTP-код. Проверьте приложение аутентификации.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        self.user = user
        self.login()
        _enforce_session_limit(user)
        _record_audit(request, user=user, success=True)
        return self.get_response()


class TwoFactorSetupView(APIView):
    """
    POST /auth/2fa/setup/

    Создаёт (или возвращает существующий неподтверждённый) TOTP-устройство
    для текущего пользователя. Возвращает otpauth:// URI для сканирования QR.

    Доступ: только аутентифицированным пользователям.
    """

    permission_classes = [IsAuthenticated]
    # JWT-only: исключает CSRF-403 от случайной /admin/-сессии (см. TwoFactorLoginView).
    authentication_classes = [JWTAuthentication]

    @extend_schema(
        summary="Настроить двухфакторную аутентификацию",
        description=(
            "Создаёт (или возвращает существующее неподтверждённое) TOTP-устройство для текущего пользователя. "
            "Возвращает otpauth:// URI для сканирования QR-кода приложением (Google Authenticator, Яндекс.Ключ и др.). "
            "После сканирования подтвердите настройку через POST /auth/2fa/verify/ с введённым кодом."
        ),
        request=None,
        responses={
            status.HTTP_200_OK: OpenApiResponse(
                description="TOTP-устройство создано. Возвращает otpauth_url для генерации QR-кода."
            ),
        },
    )
    def post(self, request: Request) -> Response:
        user = request.user
        existing = TOTPDevice.objects.filter(user=user, confirmed=False).first()
        device = existing or TOTPDevice.objects.create(user=user, name="default", confirmed=False)
        config_url = device.config_url
        return Response(
            {
                "otpauth_url": config_url,
                "message": "Отсканируйте QR-код приложением аутентификации (Google Authenticator, Яндекс.Ключ и т.п.) и подтвердите код через /auth/2fa/verify/.",
            },
            status=status.HTTP_200_OK,
        )


class TwoFactorVerifySerializer(serializers.Serializer):
    """Сериализатор для подтверждения TOTP-кода."""

    code = serializers.CharField(max_length=8, min_length=6)


class TwoFactorVerifyView(APIView):
    """
    POST /auth/2fa/verify/

    Принимает 6-значный TOTP-код, проверяет его и активирует 2FA.
    После успешной проверки устройство помечается confirmed=True,
    в UserProfile выставляется two_factor_enabled=True.

    Доступ: только аутентифицированным пользователям.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [TwoFARateThrottle]
    # JWT-only: исключает CSRF-403 от случайной /admin/-сессии (см. TwoFactorLoginView).
    authentication_classes = [JWTAuthentication]

    @extend_schema(
        summary="Подтвердить и активировать двухфакторную аутентификацию",
        description=(
            "Принимает 6-значный TOTP-код, проверяет его и активирует 2FA для пользователя. "
            "Необходимо вызвать после POST /auth/2fa/setup/."
        ),
        request=TwoFactorVerifySerializer,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="2FA успешно активирована."),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Неверный TOTP-код или нет ожидающего устройства."),
        },
    )
    def post(self, request: Request) -> Response:
        serializer = TwoFactorVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data["code"]

        device = TOTPDevice.objects.filter(user=request.user, confirmed=False).first()
        if device is None:
            return Response(
                {"detail": "Активное неподтверждённое устройство не найдено. Сначала вызовите /auth/2fa/setup/."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not device.verify_token(code):
            return Response(
                {"detail": "Неверный код. Проверьте время на устройстве и повторите."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        device.confirmed = True
        device.save(update_fields=["confirmed"])

        profile = request.user.profile  # type: ignore[union-attr]
        profile.two_factor_enabled = True
        profile.save(update_fields=["two_factor_enabled"])

        return Response(
            {"detail": "2FA успешно активирована."},
            status=status.HTTP_200_OK,
        )


class TwoFactorDisableSerializer(serializers.Serializer):
    """Сериализатор для отключения 2FA — требует текущий TOTP-код."""

    code = serializers.CharField(max_length=8, min_length=6)


class TwoFactorDisableView(APIView):
    """
    POST /auth/2fa/disable/

    Отключает 2FA для текущего пользователя.
    Требует подтверждение через текущий TOTP-код (защита от захвата сессии).

    Доступ: только аутентифицированным пользователям.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [TwoFARateThrottle]
    # JWT-only: исключает CSRF-403 от случайной /admin/-сессии (см. TwoFactorLoginView).
    authentication_classes = [JWTAuthentication]

    @extend_schema(
        summary="Отключить двухфакторную аутентификацию",
        description=(
            "Отключает 2FA для текущего пользователя. "
            "Требует текущий TOTP-код для подтверждения личности. "
            "Все TOTP-устройства аккаунта будут удалены."
        ),
        request=TwoFactorDisableSerializer,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="2FA успешно отключена."),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(
                description="Неверный TOTP-код или 2FA не активирована для этого аккаунта."
            ),
        },
    )
    def post(self, request: Request) -> Response:
        serializer = TwoFactorDisableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data["code"]

        device = TOTPDevice.objects.filter(user=request.user, confirmed=True).first()
        if device is None:
            return Response(
                {"detail": "2FA не активирована для этого аккаунта."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not device.verify_token(code):
            return Response(
                {"detail": "Неверный код. 2FA не отключена."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        TOTPDevice.objects.filter(user=request.user).delete()

        profile = request.user.profile  # type: ignore[union-attr]
        profile.two_factor_enabled = False
        profile.save(update_fields=["two_factor_enabled"])

        return Response(
            {"detail": "2FA отключена."},
            status=status.HTTP_200_OK,
        )
