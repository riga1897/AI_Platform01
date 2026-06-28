"""
Конфигурация URL-маршрутов проекта electronics_network.

API Root доступен по /api/v1/ без авторизации.
Авторизация через JWT: /auth/login/, /auth/registration/, /auth/token/refresh/.
Админ-панель доступна по /admin/.
"""

from django.contrib import admin
from django.urls import include, path
from django.views.generic.base import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from electronics_network.docs_auth import docs_admin_required
from electronics_network.spa_views import check_view, favicon_svg, spa_index
from network.admin_email_preview import EmailPreviewView
from network.auth_2fa import TwoFactorDisableView, TwoFactorLoginView, TwoFactorSetupView, TwoFactorVerifyView
from network.auth_logout import LogoutView, PasswordChangeRevokeTokensView, PasswordResetConfirmRevokeTokensView
from network.auth_throttles import PasswordResetThrottledView, RegistrationThrottledView
from network.health_views import healthz, readyz, worker_healthz
from network.views import api_root_view

urlpatterns: list = [
    # Healthcheck (no auth, no cache)
    path("healthz/", healthz, name="healthz"),
    path("readyz/", readyz, name="readyz"),
    path("worker-healthz/", worker_healthz, name="worker-healthz"),
    path("check/", check_view, name="backend-check"),
    path("check", RedirectView.as_view(url="/check/", permanent=False)),
    path("favicon.svg", favicon_svg, name="favicon-svg"),
    path("favicon.ico", RedirectView.as_view(url="/favicon.svg", permanent=False)),
    # Root: serve the React SPA in production; in dev the Vite proxy takes over.
    # API remains isolated under /api/v1/*, /auth/*, /admin/*.
    path("", spa_index, name="spa-root"),
    # Явный redirect для /admin без trailing slash (частый ручной ввод в dev).
    path("admin", RedirectView.as_view(url="/admin/", permanent=False)),
    path("admin/email-preview/", EmailPreviewView.as_view(), name="admin-email-preview"),
    path("admin/", admin.site.urls),
    # Удобство в браузере: /api/v1 без slash → /api/v1/
    path("api/v1", RedirectView.as_view(url="/api/v1/", permanent=False)),
    # Legacy redirect: /api/ → /api/v1/ (301, убрать после 2026-07-29)
    path("api/", RedirectView.as_view(url="/api/v1/", permanent=True)),
    path("api/v1/", api_root_view, name="api-root"),
    path("api/v1/", include("network.urls")),
    path("api/v1/", include("ai_assistant.urls")),
    path("api/v1/", include("marketplace_hub.urls")),
    path("api/v1/", include("payments.urls")),
    path("api/v1/", include("data_sync.urls")),
    # OpenAPI schema + UI (admin-only: is_staff или profile.account_type=ADMIN).
    # Аноним → редирект на /admin/login/?next=…; обычный пользователь → 403.
    path("api/schema/", docs_admin_required(SpectacularAPIView.as_view()), name="schema"),
    path("api/docs/", docs_admin_required(SpectacularSwaggerView.as_view(url_name="schema")), name="swagger-ui"),
    path("api/redoc/", docs_admin_required(SpectacularRedocView.as_view(url_name="schema")), name="redoc"),
    # JWT-авторизация с 2FA-challenge (переопределяет стандартный dj-rest-auth login)
    path("auth/login/", TwoFactorLoginView.as_view(), name="rest_login"),
    # Logout с отзывом refresh-токена (blacklist)
    path("auth/logout/", LogoutView.as_view(), name="rest_logout"),
    # Password change with automatic token revocation (overrides dj-rest-auth default)
    path("auth/password/change/", PasswordChangeRevokeTokensView.as_view(), name="rest_password_change"),
    # Password reset с throttle-защитой от брутфорса (переопределяет dj-rest-auth)
    path("auth/password/reset/", PasswordResetThrottledView.as_view(), name="rest_password_reset"),
    # Password reset confirm с отзывом всех токенов (переопределяет dj-rest-auth)
    path(
        "auth/password/reset/confirm/",
        PasswordResetConfirmRevokeTokensView.as_view(),
        name="rest_password_reset_confirm",
    ),
    # Registration с throttle-защитой от флуда (переопределяет dj-rest-auth)
    path("auth/registration/", RegistrationThrottledView.as_view(), name="rest_register"),
    # dj-rest-auth: password reset, token refresh, user info (logout переопределён выше)
    path("auth/", include("dj_rest_auth.urls")),
    path("auth/registration/", include("dj_rest_auth.registration.urls")),
    # OAuth Social Auth: базовые URL + провайдер-специфичные login/callback
    path("auth/social/", include("allauth.socialaccount.urls")),
    path("auth/social/", include("allauth.socialaccount.providers.google.urls")),
    path("auth/social/", include("allauth.socialaccount.providers.yandex.urls")),
    path("auth/social/", include("allauth.socialaccount.providers.vk.urls")),
    # 2FA TOTP эндпоинты
    path("auth/2fa/setup/", TwoFactorSetupView.as_view(), name="2fa-setup"),
    path("auth/2fa/verify/", TwoFactorVerifyView.as_view(), name="2fa-verify"),
    path("auth/2fa/disable/", TwoFactorDisableView.as_view(), name="2fa-disable"),
    # DRF Browsable API (Session auth для браузера)
    path("api-auth/", include("rest_framework.urls", namespace="rest_framework")),
    # Без завершающего "/" иначе раньше срабатывал catch-all ``<path:path>`` и падал spa_index.
    path("api/schema", RedirectView.as_view(url="/api/schema/", permanent=False)),
    path("api/docs", RedirectView.as_view(url="/api/docs/", permanent=False)),
    path("api/redoc", RedirectView.as_view(url="/api/redoc/", permanent=False)),
    # SPA catch-all — must be last.
    # All URL patterns above are matched first, so /admin/, /api/, /auth/ etc.
    # are always handled by Django. Only truly unmatched paths reach this view,
    # which returns the built React index.html so client-side routing works.
    # In development, the Vite dev-server proxy handles this transparently.
    path("<path:path>", spa_index, name="spa-catchall"),
]
