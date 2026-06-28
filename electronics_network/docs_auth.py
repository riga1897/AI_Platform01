"""
Admin-only access guard for OpenAPI documentation endpoints.

Usage (urls.py):
    from electronics_network.docs_auth import docs_admin_required

    path("api/docs/", docs_admin_required(SpectacularSwaggerView.as_view(...)), name="swagger-ui"),

Доступ разрешён двумя способами:

1. Аутентифицированный администратор:
   - ``request.user.is_staff is True`` или ``is_superuser is True``, **или**
   - ``request.user.profile.account_type == UserProfile.AccountType.ADMIN``.
   Поддерживаются обе схемы аутентификации:
   - Django session-cookie (как у ``/admin/``) — основной способ для браузера.
   - JWT Bearer (как у остального API) — для скриптов и тестов с заголовком.

2. HTTP Basic Auth (опционально):
   Если в настройках заданы оба ``SPECTACULAR_DOCS_USERNAME`` и
   ``SPECTACULAR_DOCS_PASSWORD`` (через переменные окружения), то запросы
   с корректными Basic Auth-учётными данными также получают доступ.
   Удобно для CI/CD, внешних инструментов и автоматизации без JWT-сессии.
   При пустых значениях (дефолт) Basic Auth не активируется.

Анонимных пользователей (без admin-сессии и без Basic Auth) редиректит на
``/admin/login/?next=<path>``.  Авторизованных не-админов — отклоняет с 403.
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Callable
from functools import wraps

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ObjectDoesNotExist
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden


def _safe_profile(user: object) -> object | None:
    """
    Безопасно достаёт ``user.profile``: для OneToOne-обратной связи Django
    бросает ``RelatedObjectDoesNotExist`` (наследник ``ObjectDoesNotExist``)
    при отсутствии связанной записи — обрабатываем это как «нет профиля».
    """
    try:
        return getattr(user, "profile", None)
    except ObjectDoesNotExist:
        return None


def _is_admin(user: object) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_staff", False) or getattr(user, "is_superuser", False):
        return True
    profile = _safe_profile(user)
    return bool(profile is not None and getattr(profile, "account_type", None) == "ADMIN")


def _check_basic_auth(request: HttpRequest) -> bool:
    """
    Return True if the request carries valid HTTP Basic Auth credentials that
    match SPECTACULAR_DOCS_USERNAME / SPECTACULAR_DOCS_PASSWORD from settings.

    Returns False when:
    - No ``Authorization: Basic …`` header is present.
    - The header is malformed or not base64-decodable.
    - The configured username or password is empty (Basic Auth disabled).
    - The credentials do not match.
    """
    docs_username: str = getattr(settings, "SPECTACULAR_DOCS_USERNAME", "")
    docs_password: str = getattr(settings, "SPECTACULAR_DOCS_PASSWORD", "")

    if not docs_username or not docs_password:
        return False

    auth_header: str = request.META.get("HTTP_AUTHORIZATION", "")
    if not auth_header.lower().startswith("basic "):
        return False

    try:
        decoded = base64.b64decode(auth_header[6:]).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return False

    if ":" not in decoded:
        return False

    username, _, password = decoded.partition(":")
    return username == docs_username and password == docs_password


def docs_admin_required(view: Callable) -> Callable:
    """
    Allow only authenticated admin users (or valid Basic Auth) to access the
    wrapped view.

    Returns 302 → /admin/login/?next=… for anonymous requests,
    403 Forbidden for authenticated non-admin users,
    and the original view response for admins / valid Basic Auth.
    """

    @wraps(view)
    def wrapped(request: HttpRequest, *args: object, **kwargs: object) -> HttpResponse:
        if _check_basic_auth(request):
            return view(request, *args, **kwargs)  # type: ignore[no-any-return]

        user = getattr(request, "user", None)

        if not (user is not None and getattr(user, "is_authenticated", False)):
            from rest_framework.exceptions import AuthenticationFailed
            from rest_framework_simplejwt.authentication import JWTAuthentication
            from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

            try:
                result = JWTAuthentication().authenticate(request)
            except (AuthenticationFailed, InvalidToken, TokenError):
                result = None
            if result is not None:
                user = result[0]
                request.user = user  # type: ignore[assignment]

        if _is_admin(user):
            return view(request, *args, **kwargs)  # type: ignore[no-any-return]

        if user is not None and getattr(user, "is_authenticated", False):
            return HttpResponseForbidden("Admin access required for API documentation.")

        return redirect_to_login(request.get_full_path(), login_url="/admin/login/")

    return wrapped
