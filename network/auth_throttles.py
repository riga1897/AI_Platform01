"""
Throttle classes for sensitive authentication endpoints.

LoginRateThrottle applies the "login" scope (env: THROTTLE_LOGIN, default "30/hour")
to /auth/login/ and /auth/password/reset/ to prevent brute-force and
credential-stuffing attacks.

TwoFARateThrottle applies the "2fa" scope (env: THROTTLE_2FA, default "10/hour")
to /auth/2fa/verify/ and /auth/2fa/disable/ to prevent TOTP brute-forcing.

RegistrationRateThrottle applies the "registration" scope
(env: THROTTLE_REGISTRATION, default "5/hour") to /auth/registration/
to prevent registration flooding.

throttled_exception_handler is registered as REST_FRAMEWORK["EXCEPTION_HANDLER"].
It delegates to DRF's default handler and, for 429 Throttled responses, injects
"retry_after_seconds" into the JSON body so clients can back off gracefully.
"""

from __future__ import annotations

import math
import ipaddress

from dj_rest_auth.registration.views import RegisterView
from dj_rest_auth.views import PasswordResetView
from rest_framework.exceptions import Throttled
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework_simplejwt.authentication import JWTAuthentication

__all__ = [
    "LoginRateThrottle",
    "TwoFARateThrottle",
    "RegistrationRateThrottle",
    "PasswordResetThrottledView",
    "RegistrationThrottledView",
]


def throttled_exception_handler(exc, context):
    """
    Custom DRF exception handler that adds ``retry_after_seconds`` to 429 bodies.

    For Throttled exceptions DRF already sets the ``Retry-After`` HTTP header;
    this handler also surfaces the wait time inside the JSON body so that API
    clients can read it without inspecting response headers.

    All other exceptions are handled by DRF's default handler unchanged.
    """
    response = drf_exception_handler(exc, context)

    if isinstance(exc, Throttled) and response is not None:
        wait = exc.wait  # float | None
        retry_after = math.ceil(wait) if wait is not None else None
        response.data["retry_after_seconds"] = retry_after

    return response


def _get_client_ip(request) -> str:
    """
    Return the client IP address from request metadata.

    Prefers the first address in X-Forwarded-For (validated via stdlib ipaddress),
    falls back to REMOTE_ADDR. Returns the string "anonymous" if neither is valid,
    so the throttle still applies in degenerate environments.
    """
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        candidate = xff.split(",")[0].strip()
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            pass

    remote = request.META.get("REMOTE_ADDR", "").strip()
    try:
        return str(ipaddress.ip_address(remote))
    except ValueError:
        return "anonymous"


class LoginRateThrottle(SimpleRateThrottle):
    """
    Stricter per-IP rate limit for authentication endpoints.

    Scope "login" maps to DEFAULT_THROTTLE_RATES["login"] in settings
    (env: THROTTLE_LOGIN, default "30/hour").

    Subclasses SimpleRateThrottle and builds the cache key from the client
    IP address. Unlike AnonRateThrottle (which skips throttling for
    authenticated users), this throttle applies to every request regardless
    of authentication status, ensuring that an attacker with a valid session
    cannot bypass the limit on /auth/login/ or /auth/password/reset/.
    """

    scope = "login"

    def get_cache_key(self, request, view) -> str:
        ip = _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ip}


class PasswordResetThrottledView(PasswordResetView):
    """
    POST /auth/password/reset/

    Identical to dj-rest-auth PasswordResetView but with the "login"
    throttle scope applied to guard against enumeration / flooding attacks.

    Публичный endpoint: оставляем только JWTAuthentication, чтобы случайная
    Django-сессия (например, открытая /admin/) не триггерила CSRF-проверку
    SessionAuthentication → 403.
    """

    throttle_classes = [LoginRateThrottle]
    authentication_classes = [JWTAuthentication]


class TwoFARateThrottle(SimpleRateThrottle):
    """
    Per-IP rate limit for 2FA endpoints.

    Scope "2fa" maps to DEFAULT_THROTTLE_RATES["2fa"] in settings
    (env: THROTTLE_2FA, default "10/hour"). Applied to /auth/2fa/verify/
    and /auth/2fa/disable/ to prevent brute-forcing TOTP codes.
    """

    scope = "2fa"

    def get_cache_key(self, request, view) -> str:
        ip = _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ip}


class RegistrationRateThrottle(SimpleRateThrottle):
    """
    Per-IP rate limit for the registration endpoint.

    Scope "registration" maps to DEFAULT_THROTTLE_RATES["registration"]
    (env: THROTTLE_REGISTRATION, default "5/hour"). Applied to
    /auth/registration/ to prevent registration flooding.
    """

    scope = "registration"

    def get_cache_key(self, request, view) -> str:
        ip = _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ip}


class RegistrationThrottledView(RegisterView):
    """
    POST /auth/registration/

    Identical to dj-rest-auth RegisterView but with the "registration"
    throttle scope applied to prevent registration flooding.

    Публичный endpoint: оставляем только JWTAuthentication, чтобы случайная
    Django-сессия (например, открытая /admin/) не триггерила CSRF-проверку
    SessionAuthentication → 403.
    """

    throttle_classes = [RegistrationRateThrottle]
    authentication_classes = [JWTAuthentication]
