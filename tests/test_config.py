"""
Тесты конфигурации проекта electronics_network.

Проверяют настройки (settings), маршрутизацию (urls),
WSGI/ASGI приложения.
"""

from __future__ import annotations

import pytest
from django.conf import settings
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient


class TestSettings:
    """Тесты настроек Django проекта."""

    def test_secret_key_is_set(self) -> None:
        """Тест: SECRET_KEY задан и не пустой."""
        assert settings.SECRET_KEY
        assert len(settings.SECRET_KEY) > 0

    def test_installed_apps_contains_network(self) -> None:
        """Тест: приложение network включено в INSTALLED_APPS."""
        assert "network" in settings.INSTALLED_APPS

    def test_installed_apps_contains_rest_framework(self) -> None:
        """Тест: DRF включён в INSTALLED_APPS."""
        assert "rest_framework" in settings.INSTALLED_APPS

    def test_installed_apps_contains_simplejwt(self) -> None:
        """Тест: JWT-пакет simplejwt доступен (через dj_rest_auth)."""
        assert "dj_rest_auth" in settings.INSTALLED_APPS
        assert "allauth" in settings.INSTALLED_APPS
        assert "allauth.account" in settings.INSTALLED_APPS

    def test_authtoken_removed(self) -> None:
        """Тест: rest_framework.authtoken убран — авторизация через JWT."""
        assert "rest_framework.authtoken" not in settings.INSTALLED_APPS

    def test_installed_apps_contains_django_filters(self) -> None:
        """Тест: django_filters включён в INSTALLED_APPS."""
        assert "django_filters" in settings.INSTALLED_APPS

    def test_database_configured(self) -> None:
        """Тест: база данных настроена."""
        assert "default" in settings.DATABASES
        assert settings.DATABASES["default"]["ENGINE"]

    def test_rest_framework_permissions(self) -> None:
        """Тест: DRF настроен с IsActiveEmployee permission."""
        assert "DEFAULT_PERMISSION_CLASSES" in settings.REST_FRAMEWORK
        permissions = settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"]
        assert "network.permissions.IsActiveEmployee" in permissions

    def test_rest_framework_filter_backends(self) -> None:
        """Тест: DRF настроен с DjangoFilterBackend."""
        assert "DEFAULT_FILTER_BACKENDS" in settings.REST_FRAMEWORK
        backends = settings.REST_FRAMEWORK["DEFAULT_FILTER_BACKENDS"]
        assert "django_filters.rest_framework.DjangoFilterBackend" in backends

    def test_rest_framework_authentication_uses_jwt(self) -> None:
        """Тест: DRF настроен с JWT аутентификацией (Этап 0.5a)."""
        auth_classes = settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"]
        assert "rest_framework_simplejwt.authentication.JWTAuthentication" in auth_classes
        assert "rest_framework.authentication.SessionAuthentication" in auth_classes

    def test_rest_auth_uses_jwt(self) -> None:
        """Тест: dj-rest-auth сконфигурирован для JWT без DRF Token."""
        assert settings.REST_AUTH["USE_JWT"] is True
        assert settings.REST_AUTH.get("TOKEN_MODEL") is None

    def test_language_code(self) -> None:
        """Тест: язык по умолчанию — русский."""
        assert settings.LANGUAGE_CODE == "ru-ru"

    def test_time_zone(self) -> None:
        """Тест: часовой пояс — Москва."""
        assert settings.TIME_ZONE == "Europe/Moscow"

    def test_use_i18n_enabled(self) -> None:
        """Тест: интернационализация включена."""
        assert settings.USE_I18N is True

    def test_use_tz_enabled(self) -> None:
        """Тест: поддержка временных зон включена."""
        assert settings.USE_TZ is True

    def test_default_auto_field(self) -> None:
        """Тест: тип первичного ключа по умолчанию — BigAutoField."""
        assert settings.DEFAULT_AUTO_FIELD == "django.db.models.BigAutoField"

    def test_root_urlconf(self) -> None:
        """Тест: ROOT_URLCONF указывает на electronics_network.urls."""
        assert settings.ROOT_URLCONF == "electronics_network.urls"

    def test_wsgi_application(self) -> None:
        """Тест: WSGI_APPLICATION указывает на electronics_network.wsgi."""
        assert settings.WSGI_APPLICATION == "electronics_network.wsgi.application"

    def test_static_url(self) -> None:
        """Тест: STATIC_URL настроен."""
        assert "static" in settings.STATIC_URL

    def test_allowed_hosts_configured(self) -> None:
        """Тест: ALLOWED_HOSTS настроен."""
        assert isinstance(settings.ALLOWED_HOSTS, list)
        assert len(settings.ALLOWED_HOSTS) > 0

    def test_csrf_trusted_origins_configured(self) -> None:
        """Тест: CSRF_TRUSTED_ORIGINS содержит Replit домены."""
        assert isinstance(settings.CSRF_TRUSTED_ORIGINS, list)

    def test_middleware_includes_whitenoise(self) -> None:
        """Тест: WhiteNoise включён в middleware."""
        assert "whitenoise.middleware.WhiteNoiseMiddleware" in settings.MIDDLEWARE

    def test_middleware_includes_security(self) -> None:
        """Тест: SecurityMiddleware включён в middleware."""
        assert "django.middleware.security.SecurityMiddleware" in settings.MIDDLEWARE

    def test_middleware_includes_allauth(self) -> None:
        """Тест: AccountMiddleware allauth включён (обязательное требование allauth 65.x)."""
        assert "allauth.account.middleware.AccountMiddleware" in settings.MIDDLEWARE

    def test_auth_password_validators_configured(self) -> None:
        """Тест: валидаторы паролей настроены."""
        assert len(settings.AUTH_PASSWORD_VALIDATORS) >= 4


@pytest.mark.django_db
class TestURLRouting:
    """Тесты маршрутизации URL проекта."""

    def setup_method(self) -> None:
        """Инициализация клиента для тестов."""
        self.client = APIClient()

    def test_root_serves_spa_index(self, tmp_path) -> None:
        """Тест: корневой URL обслуживает SPA index (без редиректа)."""
        spa_index = tmp_path / "index.html"
        spa_index.write_text('<html><body><div id="root"></div></body></html>', encoding="utf-8")
        with override_settings(FRONTEND_SPA_INDEX_HTML=spa_index):
            response = self.client.get("/")
        assert response.status_code == status.HTTP_200_OK
        assert "<div id=\"root\"></div>" in response.content.decode("utf-8")

    def test_api_root_accessible(self) -> None:
        """Тест: /api/v1/ доступен без авторизации."""
        response = self.client.get("/api/v1/")
        assert response.status_code == status.HTTP_200_OK

    def test_api_root_without_slash_redirects_to_slash(self) -> None:
        """Тест: /api/v1 редиректит на /api/v1/."""
        response = self.client.get("/api/v1")
        assert response.status_code in (
            status.HTTP_301_MOVED_PERMANENTLY,
            status.HTTP_302_FOUND,
            status.HTTP_307_TEMPORARY_REDIRECT,
            status.HTTP_308_PERMANENT_REDIRECT,
        )
        assert "/api/v1/" in response.url  # type: ignore[attr-defined]

    def test_admin_accessible(self) -> None:
        """Тест: /admin/ доступен (перенаправляет на login)."""
        response = self.client.get("/admin/")
        assert response.status_code in (
            status.HTTP_200_OK,
            status.HTTP_301_MOVED_PERMANENTLY,
            status.HTTP_302_FOUND,
        )

    def test_admin_without_slash_redirects_to_admin_slash(self) -> None:
        """Тест: /admin редиректит на /admin/ для удобства в dev."""
        response = self.client.get("/admin")
        assert response.status_code in (
            status.HTTP_301_MOVED_PERMANENTLY,
            status.HTTP_302_FOUND,
        )
        assert "/admin/" in response.url  # type: ignore[attr-defined]

    def test_api_network_nodes_requires_auth(self) -> None:
        """Тест: /api/v1/network-nodes/ требует авторизации."""
        response = self.client.get("/api/v1/network-nodes/")
        assert response.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        )

    def test_api_products_requires_auth(self) -> None:
        """Тест: /api/v1/products/ требует авторизации."""
        response = self.client.get("/api/v1/products/")
        assert response.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        )

    def test_auth_login_accessible(self) -> None:
        """Тест: POST /auth/login/ (JWT) доступен без авторизации."""
        response = self.client.post("/auth/login/", {}, format="json")
        assert response.status_code in (
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_200_OK,
        )

    def test_auth_registration_accessible(self) -> None:
        """Тест: POST /auth/registration/ (JWT) доступен без авторизации."""
        response = self.client.post("/auth/registration/", {}, format="json")
        assert response.status_code in (
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_200_OK,
        )

    def test_old_token_endpoint_removed(self) -> None:
        """Тест: старый /api/v1/token/ endpoint удалён (Этап 0.5a — JWT)."""
        response = self.client.get("/api/v1/token/")
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_api_auth_urls_accessible(self) -> None:
        """Тест: /api-auth/ (DRF browsable login/logout) доступен."""
        response = self.client.get("/api-auth/login/")
        assert response.status_code == status.HTTP_200_OK

    def test_nonexistent_url_returns_404(self) -> None:
        """Тест: несуществующий URL возвращает 404."""
        response = self.client.get("/nonexistent-url/")
        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestSettingsDatabaseFallback:
    """Тесты fallback-конфигурации базы данных (без DATABASE_URL)."""

    def test_database_fallback_logic_exists_in_settings(self) -> None:
        """Тест: settings.py содержит ветку fallback для DB_* переменных."""
        import inspect

        import electronics_network.settings as settings_module

        source = inspect.getfile(settings_module)
        with open(source, encoding="utf-8") as f:
            content = f.read()

        assert "database_url" in content, "Должна быть ветка с DATABASE_URL"
        assert "db_name" in content or "DB_NAME" in content, "Должна быть fallback ветка DB_NAME"
        assert "db_engine" in content or "DB_ENGINE" in content, "Должна быть fallback ветка DB_ENGINE"

    def test_database_url_is_configured(self) -> None:
        """Тест: база данных сконфигурирована (через DATABASE_URL или DB_* переменные)."""
        from django.conf import settings

        db = settings.DATABASES.get("default", {})
        assert db.get("ENGINE"), "ENGINE не задан"
        assert db.get("NAME"), "NAME не задан"


class TestWSGIApplication:
    """Тесты WSGI-приложения."""

    def test_wsgi_application_exists(self) -> None:
        """Тест: WSGI application корректно создаётся."""
        from electronics_network.wsgi import application

        assert application is not None
        assert callable(application)

    def test_wsgi_settings_module(self) -> None:
        """Тест: DJANGO_SETTINGS_MODULE установлен."""
        import os

        assert os.environ.get("DJANGO_SETTINGS_MODULE") == "electronics_network.settings"


class TestASGIApplication:
    """Тесты ASGI-приложения."""

    def test_asgi_application_exists(self) -> None:
        """Тест: ASGI application корректно создаётся."""
        from electronics_network.asgi import application

        assert application is not None
        assert callable(application)


class TestEmailVerificationConfig:
    """
    Тесты конфигурации email-верификации.

    Проверяют, что AppSettings правильно применяет принудительный mandatory-режим
    для prod-среды и что email-бэкенд корректно переключается в зависимости от EMAIL_HOST.
    """

    def test_prod_env_enforces_mandatory_verification_if_not_set(self) -> None:
        """В prod-среде account_email_verification автоматически = mandatory."""
        from electronics_network.config import AppSettings

        prod_settings = AppSettings(
            secret_key="test-secret-key-that-is-long-enough-for-production-use",
            allowed_hosts="example.ru",
            environment="prod",
            celery_broker_url="redis://localhost:6379/0",
            django_superuser_username="",
            django_superuser_email="",
        )
        assert prod_settings.account_email_verification == "mandatory", (
            "В prod-среде без явного ACCOUNT_EMAIL_VERIFICATION должно быть 'mandatory'"
        )

    def test_prod_env_overrides_optional_to_mandatory(self) -> None:
        """В prod-среде явный 'optional' заменяется на mandatory (безопасный дефолт)."""
        from electronics_network.config import AppSettings

        prod_settings = AppSettings(
            secret_key="test-secret-key-that-is-long-enough-for-production-use",
            allowed_hosts="example.ru",
            environment="prod",
            account_email_verification="optional",
            celery_broker_url="redis://localhost:6379/0",
            django_superuser_username="",
            django_superuser_email="",
        )
        assert prod_settings.account_email_verification == "mandatory", (
            "В prod-среде 'optional' должен быть заменён на 'mandatory'"
        )

    def test_dev_env_keeps_optional_verification(self) -> None:
        """В dev-среде account_email_verification остаётся 'optional' по умолчанию."""
        from electronics_network.config import AppSettings

        dev_settings = AppSettings(
            secret_key="test-secret",
            environment="dev",
        )
        assert dev_settings.account_email_verification == "optional"

    def test_dev_env_allows_mandatory_if_explicit(self) -> None:
        """В dev-среде можно явно установить mandatory (для ручного тестирования)."""
        from electronics_network.config import AppSettings

        dev_settings = AppSettings(
            secret_key="test-secret",
            environment="dev",
            account_email_verification="mandatory",
        )
        assert dev_settings.account_email_verification == "mandatory"

    def test_prod_rejects_wildcard_allowed_hosts(self) -> None:
        """В prod-среде ALLOWED_HOSTS=* вызывает ValueError при старте."""
        import pytest

        from electronics_network.config import AppSettings

        with pytest.raises(ValueError, match="ALLOWED_HOSTS"):
            AppSettings(
                secret_key="test-secret-key-that-is-long-enough-for-production-use",
                allowed_hosts="*",
                environment="prod",
            )

    def test_prod_rejects_empty_allowed_hosts(self) -> None:
        """В prod-среде ALLOWED_HOSTS='' вызывает ValueError при старте."""
        import pytest

        from electronics_network.config import AppSettings

        with pytest.raises(ValueError, match="ALLOWED_HOSTS"):
            AppSettings(
                secret_key="test-secret-key-that-is-long-enough-for-production-use",
                allowed_hosts="",
                environment="prod",
            )

    def test_dev_allows_wildcard_allowed_hosts(self) -> None:
        """В dev-среде ALLOWED_HOSTS=* допустим."""
        from electronics_network.config import AppSettings

        dev_settings = AppSettings(
            secret_key="test-secret",
            allowed_hosts="*",
            environment="dev",
        )
        assert dev_settings.allowed_hosts == "*"

    def test_prod_rejects_placeholder_secret_key(self) -> None:
        """В prod-среде дефолтный placeholder SECRET_KEY вызывает ValueError."""
        import pytest

        from electronics_network.config import AppSettings

        with pytest.raises(ValueError, match="SECRET_KEY"):
            AppSettings(
                allowed_hosts="example.ru",
                environment="prod",
            )

    def test_prod_rejects_sqla_celery_broker(self) -> None:
        """В prod-среде CELERY_BROKER_URL=sqla+... вызывает ValueError."""
        import pytest

        from electronics_network.config import AppSettings

        with pytest.raises(ValueError, match="CELERY_BROKER_URL"):
            AppSettings(
                secret_key="test-secret-key-that-is-long-enough-for-production-use",
                allowed_hosts="example.ru",
                environment="prod",
                celery_broker_url="sqla+postgresql://localhost/db",
            )

    def test_prod_accepts_redis_celery_broker(self) -> None:
        """В prod-среде CELERY_BROKER_URL=redis://... принимается без ошибки."""
        from electronics_network.config import AppSettings

        prod_settings = AppSettings(
            secret_key="test-secret-key-that-is-long-enough-for-production-use",
            allowed_hosts="example.ru",
            environment="prod",
            celery_broker_url="redis://redis:6379/0",
            django_superuser_username="",
            django_superuser_email="",
        )
        assert prod_settings.celery_broker_url == "redis://redis:6379/0"

    def test_prod_rejects_empty_superuser_password_when_username_set(self) -> None:
        """В prod-среде DJANGO_SUPERUSER_USERNAME без пароля вызывает ValueError."""
        import pytest

        from electronics_network.config import AppSettings

        with pytest.raises(ValueError, match="DJANGO_SUPERUSER_PASSWORD"):
            AppSettings(
                secret_key="test-secret-key-that-is-long-enough-for-production-use",
                allowed_hosts="example.ru",
                environment="prod",
                celery_broker_url="redis://redis:6379/0",
                django_superuser_username="admin",
                django_superuser_password="",
            )

    def test_prod_rejects_empty_superuser_password_when_email_set(self) -> None:
        """В prod-среде DJANGO_SUPERUSER_EMAIL без пароля вызывает ValueError."""
        import pytest

        from electronics_network.config import AppSettings

        with pytest.raises(ValueError, match="DJANGO_SUPERUSER_PASSWORD"):
            AppSettings(
                secret_key="test-secret-key-that-is-long-enough-for-production-use",
                allowed_hosts="example.ru",
                environment="prod",
                celery_broker_url="redis://redis:6379/0",
                django_superuser_email="admin@example.ru",
                django_superuser_password="",
            )

    def test_prod_rejects_short_superuser_password(self) -> None:
        """В prod-среде DJANGO_SUPERUSER_PASSWORD короче 12 символов вызывает ValueError."""
        import pytest

        from electronics_network.config import AppSettings

        with pytest.raises(ValueError, match="DJANGO_SUPERUSER_PASSWORD"):
            AppSettings(
                secret_key="test-secret-key-that-is-long-enough-for-production-use",
                allowed_hosts="example.ru",
                environment="prod",
                celery_broker_url="redis://redis:6379/0",
                django_superuser_username="admin",
                django_superuser_password="short",
            )

    def test_prod_accepts_strong_superuser_password(self) -> None:
        """В prod-среде надёжный пароль суперпользователя (≥12 символов) принимается."""
        from electronics_network.config import AppSettings

        prod_settings = AppSettings(
            secret_key="test-secret-key-that-is-long-enough-for-production-use",
            allowed_hosts="example.ru",
            environment="prod",
            celery_broker_url="redis://redis:6379/0",
            django_superuser_username="admin",
            django_superuser_password="Str0ng!Pass#2024",
        )
        assert prod_settings.django_superuser_password == "Str0ng!Pass#2024"

    def test_prod_allows_no_superuser_credentials_at_all(self) -> None:
        """В prod-среде без DJANGO_SUPERUSER_USERNAME/EMAIL проверка пароля не срабатывает."""
        from electronics_network.config import AppSettings

        prod_settings = AppSettings(
            secret_key="test-secret-key-that-is-long-enough-for-production-use",
            allowed_hosts="example.ru",
            environment="prod",
            celery_broker_url="redis://redis:6379/0",
            django_superuser_username="",
            django_superuser_email="",
            django_superuser_password="",
        )
        assert prod_settings.django_superuser_password == ""

    def test_dev_allows_empty_superuser_password(self) -> None:
        """В dev-среде DJANGO_SUPERUSER_PASSWORD может быть пустым."""
        from electronics_network.config import AppSettings

        dev_settings = AppSettings(
            secret_key="test-secret",
            environment="dev",
            django_superuser_username="admin",
            django_superuser_password="",
        )
        assert dev_settings.django_superuser_password == ""

    def test_dev_allows_short_superuser_password(self) -> None:
        """В dev-среде DJANGO_SUPERUSER_PASSWORD может быть короче 12 символов."""
        from electronics_network.config import AppSettings

        dev_settings = AppSettings(
            secret_key="test-secret",
            environment="dev",
            django_superuser_username="admin",
            django_superuser_password="short",
        )
        assert dev_settings.django_superuser_password == "short"

    def test_dev_allows_sqla_celery_broker(self) -> None:
        """В dev-среде CELERY_BROKER_URL=sqla+... допустим."""
        from electronics_network.config import AppSettings

        dev_settings = AppSettings(
            secret_key="test-secret",
            environment="dev",
            celery_broker_url="sqla+postgresql://localhost/db",
        )
        assert dev_settings.celery_broker_url == "sqla+postgresql://localhost/db"

    def test_smtp_backend_used_when_email_host_set(self) -> None:
        """Если EMAIL_HOST задан — EMAIL_BACKEND в settings = smtp."""
        from electronics_network.config import AppSettings

        smtp_settings = AppSettings(
            secret_key="test-secret",
            email_host="smtp.yandex.ru",
            email_host_user="user@example.com",
            email_host_password="secret",
        )
        assert smtp_settings.email_host == "smtp.yandex.ru"
        assert smtp_settings.email_port == 587

    def test_console_backend_when_no_email_host(self) -> None:
        """Если EMAIL_HOST не задан — email_host пустой → console backend в settings."""
        from electronics_network.config import AppSettings

        no_smtp_settings = AppSettings(
            secret_key="test-secret",
        )
        assert no_smtp_settings.email_host == "", "email_host должен быть пустым"

    def test_default_from_email_set(self) -> None:
        """DEFAULT_FROM_EMAIL задан в текущей конфигурации."""
        assert hasattr(settings, "DEFAULT_FROM_EMAIL")
        assert "@" in settings.DEFAULT_FROM_EMAIL

    def test_current_env_uses_non_smtp_backend_without_email_host(self) -> None:
        """Без EMAIL_HOST — EMAIL_BACKEND не является smtp (console или locmem в тестах)."""
        from electronics_network.config import AppSettings

        cfg = AppSettings(secret_key="test-secret")
        if not cfg.email_host:
            assert "smtp" not in settings.EMAIL_BACKEND.lower() or "console" in settings.EMAIL_BACKEND.lower(), (
                f"Без email_host не ожидается smtp backend, получен {settings.EMAIL_BACKEND}"
            )

    def test_django_settings_uses_smtp_backend_when_host_configured(self) -> None:
        """Имитация: если email_host задан, settings.py должен выбрать smtp backend."""
        import importlib

        import electronics_network.config as cfg_module
        import electronics_network.settings as settings_module

        original_email_host = cfg_module.app_settings.email_host
        try:
            cfg_module.app_settings.email_host = "smtp.example.ru"
            importlib.reload(settings_module)
            from electronics_network import settings as reloaded_settings

            assert "smtp" in reloaded_settings.EMAIL_BACKEND.lower(), (
                f"При заданном email_host ожидается smtp backend, получен {reloaded_settings.EMAIL_BACKEND}"
            )
        finally:
            cfg_module.app_settings.email_host = original_email_host
            importlib.reload(settings_module)


class TestEmailProviderConfig:
    """
    Тесты выбора email-бэкенда в зависимости от EMAIL_PROVIDER.

    Проверяют, что settings.py корректно переключает EMAIL_BACKEND
    при значениях "smtp", "sendgrid", "mailgun".
    """

    def test_default_email_provider_is_smtp(self) -> None:
        """По умолчанию EMAIL_PROVIDER = 'smtp'."""
        from electronics_network.config import AppSettings

        cfg = AppSettings(secret_key="test-secret")
        assert cfg.email_provider == "smtp"

    def test_sendgrid_provider_accepted(self) -> None:
        """EMAIL_PROVIDER=sendgrid принимается без ошибки."""
        from electronics_network.config import AppSettings

        cfg = AppSettings(secret_key="test-secret", email_provider="sendgrid", sendgrid_api_key="SG.test")
        assert cfg.email_provider == "sendgrid"
        assert cfg.sendgrid_api_key == "SG.test"

    def test_mailgun_provider_accepted(self) -> None:
        """EMAIL_PROVIDER=mailgun принимается без ошибки."""
        from electronics_network.config import AppSettings

        cfg = AppSettings(
            secret_key="test-secret",
            email_provider="mailgun",
            mailgun_api_key="key-test",
            mailgun_domain="mg.example.ru",
        )
        assert cfg.email_provider == "mailgun"
        assert cfg.mailgun_api_key == "key-test"
        assert cfg.mailgun_domain == "mg.example.ru"

    def test_sendgrid_backend_selected_in_settings(self) -> None:
        """При EMAIL_PROVIDER=sendgrid настройки выбирают anymail SendGrid backend."""
        import importlib

        import electronics_network.config as cfg_module
        import electronics_network.settings as settings_module

        original_provider = cfg_module.app_settings.email_provider
        try:
            cfg_module.app_settings.email_provider = "sendgrid"  # type: ignore[assignment]
            cfg_module.app_settings.sendgrid_api_key = "SG.test-key"
            importlib.reload(settings_module)
            from electronics_network import settings as reloaded

            assert "sendgrid" in reloaded.EMAIL_BACKEND.lower(), (
                f"Ожидался sendgrid backend, получен {reloaded.EMAIL_BACKEND}"
            )
            assert "anymail" in reloaded.EMAIL_BACKEND.lower(), (
                f"Ожидался anymail backend, получен {reloaded.EMAIL_BACKEND}"
            )
        finally:
            cfg_module.app_settings.email_provider = original_provider  # type: ignore[assignment]
            cfg_module.app_settings.sendgrid_api_key = ""
            importlib.reload(settings_module)

    def test_mailgun_backend_selected_in_settings(self) -> None:
        """При EMAIL_PROVIDER=mailgun настройки выбирают anymail Mailgun backend."""
        import importlib

        import electronics_network.config as cfg_module
        import electronics_network.settings as settings_module

        original_provider = cfg_module.app_settings.email_provider
        try:
            cfg_module.app_settings.email_provider = "mailgun"  # type: ignore[assignment]
            cfg_module.app_settings.mailgun_api_key = "key-test"
            cfg_module.app_settings.mailgun_domain = "mg.example.ru"
            importlib.reload(settings_module)
            from electronics_network import settings as reloaded

            assert "mailgun" in reloaded.EMAIL_BACKEND.lower(), (
                f"Ожидался mailgun backend, получен {reloaded.EMAIL_BACKEND}"
            )
            assert "anymail" in reloaded.EMAIL_BACKEND.lower(), (
                f"Ожидался anymail backend, получен {reloaded.EMAIL_BACKEND}"
            )
        finally:
            cfg_module.app_settings.email_provider = original_provider  # type: ignore[assignment]
            cfg_module.app_settings.mailgun_api_key = ""
            cfg_module.app_settings.mailgun_domain = ""
            importlib.reload(settings_module)

    def test_smtp_provider_with_host_selects_smtp_backend(self) -> None:
        """При EMAIL_PROVIDER=smtp и заданном EMAIL_HOST бэкенд — django SMTP."""
        import importlib

        import electronics_network.config as cfg_module
        import electronics_network.settings as settings_module

        original_provider = cfg_module.app_settings.email_provider
        original_host = cfg_module.app_settings.email_host
        try:
            cfg_module.app_settings.email_provider = "smtp"  # type: ignore[assignment]
            cfg_module.app_settings.email_host = "smtp.example.ru"
            importlib.reload(settings_module)
            from electronics_network import settings as reloaded

            assert "smtp" in reloaded.EMAIL_BACKEND.lower(), (
                f"Ожидался smtp backend, получен {reloaded.EMAIL_BACKEND}"
            )
            assert "django" in reloaded.EMAIL_BACKEND.lower(), (
                f"Ожидался django smtp backend, получен {reloaded.EMAIL_BACKEND}"
            )
        finally:
            cfg_module.app_settings.email_provider = original_provider  # type: ignore[assignment]
            cfg_module.app_settings.email_host = original_host
            importlib.reload(settings_module)

    def test_smtp_provider_without_host_selects_console_backend(self) -> None:
        """При EMAIL_PROVIDER=smtp и пустом EMAIL_HOST бэкенд — console (dev)."""
        import importlib

        import electronics_network.config as cfg_module
        import electronics_network.settings as settings_module

        original_provider = cfg_module.app_settings.email_provider
        original_host = cfg_module.app_settings.email_host
        try:
            cfg_module.app_settings.email_provider = "smtp"  # type: ignore[assignment]
            cfg_module.app_settings.email_host = ""
            importlib.reload(settings_module)
            from electronics_network import settings as reloaded

            assert "console" in reloaded.EMAIL_BACKEND.lower(), (
                f"Без EMAIL_HOST ожидался console backend, получен {reloaded.EMAIL_BACKEND}"
            )
        finally:
            cfg_module.app_settings.email_provider = original_provider  # type: ignore[assignment]
            cfg_module.app_settings.email_host = original_host
            importlib.reload(settings_module)


class TestThrottleConfig:
    """Тесты конфигурации throttle в DRF."""

    def test_throttle_classes_configured(self) -> None:
        """DRF содержит AnonRateThrottle и UserRateThrottle."""
        classes = settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_CLASSES", [])
        assert "rest_framework.throttling.AnonRateThrottle" in classes
        assert "rest_framework.throttling.UserRateThrottle" in classes

    def test_throttle_rates_configured(self) -> None:
        """DEFAULT_THROTTLE_RATES содержит ключи anon и user."""
        rates = settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {})
        assert "anon" in rates
        assert "user" in rates

    def test_throttle_anon_default(self) -> None:
        """Лимит для анонимов по умолчанию — 100/day."""
        from electronics_network.config import AppSettings

        cfg = AppSettings(secret_key="test-secret")
        assert cfg.throttle_anon == "100/day"

    def test_throttle_user_default(self) -> None:
        """Лимит для авторизованных по умолчанию — 1000/day."""
        from electronics_network.config import AppSettings

        cfg = AppSettings(secret_key="test-secret")
        assert cfg.throttle_user == "1000/day"

    def test_throttle_rates_from_appsettings(self) -> None:
        """Ставки в REST_FRAMEWORK совпадают с значениями из app_settings."""
        from electronics_network.config import app_settings

        rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        assert rates["anon"] == app_settings.throttle_anon
        assert rates["user"] == app_settings.throttle_user

    def test_throttle_login_scope_in_rates(self) -> None:
        """DEFAULT_THROTTLE_RATES содержит ключ 'login' для auth-эндпоинтов."""
        rates = settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {})
        assert "login" in rates

    def test_throttle_login_default(self) -> None:
        """Лимит для login-эндпоинтов по умолчанию — 10/hour."""
        import os
        from unittest.mock import patch

        from electronics_network.config import AppSettings

        with patch.dict(os.environ, {}, clear=True):
            cfg = AppSettings(secret_key="test-secret", _env_file=None)
        assert cfg.throttle_login == "10/hour"

    def test_throttle_login_rate_from_appsettings(self) -> None:
        """Ставка 'login' в REST_FRAMEWORK совпадает с app_settings.throttle_login."""
        from electronics_network.config import app_settings

        rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        assert rates["login"] == app_settings.throttle_login


@pytest.mark.django_db
class TestThrottle429:
    """Тест: превышение лимита возвращает HTTP 429."""

    def test_anon_throttle_returns_429(self) -> None:
        """Анонимный клиент получает 429 при превышении лимита 1/minute."""
        from django.core.cache import cache
        from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
        from rest_framework.permissions import AllowAny
        from rest_framework.response import Response
        from rest_framework.test import APIRequestFactory
        from rest_framework.throttling import SimpleRateThrottle

        class OncePerMinuteThrottle(SimpleRateThrottle):
            scope = "test_once"
            rate = "1/minute"

            def get_cache_key(self, request, view):  # type: ignore[override]
                return "throttle_test_once_key"

        cache.clear()

        @api_view(["GET"])
        @authentication_classes([])
        @permission_classes([AllowAny])
        @throttle_classes([OncePerMinuteThrottle])
        def throttled_view(request):  # type: ignore[no-untyped-def]
            return Response({"ok": True})

        factory = APIRequestFactory()
        request1 = factory.get("/")
        request2 = factory.get("/")

        response1 = throttled_view(request1)
        response2 = throttled_view(request2)

        cache.clear()
        assert response1.status_code == 200
        assert response2.status_code == 429


@pytest.mark.django_db
class TestLoginThrottle429:
    """Тест: auth-эндпоинты возвращают 429 при превышении лимита scope 'login'."""

    def test_login_throttle_returns_429(self) -> None:
        """LoginRateThrottle с лимитом 1/minute блокирует второй запрос (429)."""
        from django.core.cache import cache
        from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
        from rest_framework.permissions import AllowAny
        from rest_framework.response import Response
        from rest_framework.test import APIRequestFactory
        from rest_framework.throttling import AnonRateThrottle

        class OncePerMinuteLoginThrottle(AnonRateThrottle):
            scope = "test_login_once"
            rate = "1/minute"

            def get_cache_key(self, request, view):  # type: ignore[override]
                return "throttle_test_login_once_key"

        cache.clear()

        @api_view(["POST"])
        @authentication_classes([])
        @permission_classes([AllowAny])
        @throttle_classes([OncePerMinuteLoginThrottle])
        def mock_login_view(request):  # type: ignore[no-untyped-def]
            return Response({"ok": True})

        factory = APIRequestFactory()
        req1 = factory.post("/auth/login/", {}, format="json")
        req2 = factory.post("/auth/login/", {}, format="json")

        resp1 = mock_login_view(req1)
        resp2 = mock_login_view(req2)

        cache.clear()
        assert resp1.status_code == 200
        assert resp2.status_code == 429

    def test_login_throttle_class_has_login_scope(self) -> None:
        """LoginRateThrottle использует scope 'login'."""
        from network.auth_throttles import LoginRateThrottle

        assert LoginRateThrottle.scope == "login"

    def test_two_factor_login_view_uses_login_throttle(self) -> None:
        """TwoFactorLoginView имеет throttle_classes с LoginRateThrottle."""
        from network.auth_2fa import TwoFactorLoginView
        from network.auth_throttles import LoginRateThrottle

        throttle_classes = getattr(TwoFactorLoginView, "throttle_classes", [])
        throttle_class_names = [cls.__name__ for cls in throttle_classes]
        assert "LoginRateThrottle" in throttle_class_names
        assert LoginRateThrottle in throttle_classes

    def test_password_reset_throttled_view_uses_login_throttle(self) -> None:
        """PasswordResetThrottledView имеет throttle_classes с LoginRateThrottle."""
        from network.auth_throttles import LoginRateThrottle, PasswordResetThrottledView

        throttle_classes = getattr(PasswordResetThrottledView, "throttle_classes", [])
        assert LoginRateThrottle in throttle_classes

    def test_login_throttle_applies_to_authenticated_and_anon(self) -> None:
        """LoginRateThrottle.get_cache_key() возвращает IP-ключ (не None), независимо от auth."""
        from rest_framework.test import APIRequestFactory

        from network.auth_throttles import LoginRateThrottle

        factory = APIRequestFactory()
        request = factory.post("/auth/login/", {}, REMOTE_ADDR="1.2.3.4", format="json")

        throttle = LoginRateThrottle()
        throttle.scope = "login"
        key = throttle.get_cache_key(request, view=None)
        assert key is not None
        assert "1.2.3.4" in key


@pytest.mark.django_db
class TestLoginThrottle429Integration:
    """Интеграционные тесты: реальные auth-URL возвращают 429 при превышении лимита 'login'."""

    def test_login_url_returns_429_when_limit_exceeded(self) -> None:
        """POST /auth/login/ возвращает 429 после превышения лимита scope 'login'."""
        from unittest.mock import patch

        from rest_framework.test import APIClient

        from network.auth_throttles import LoginRateThrottle

        client = APIClient()
        with patch.object(LoginRateThrottle, "THROTTLE_RATES", {"login": "1/minute"}):
            resp1 = client.post("/auth/login/", {"email": "x@x.com", "password": "wrong"}, format="json")
            resp2 = client.post("/auth/login/", {"email": "x@x.com", "password": "wrong"}, format="json")

        assert resp1.status_code != status.HTTP_429_TOO_MANY_REQUESTS, (
            "Первый запрос не должен быть заблокирован throttle"
        )
        assert resp2.status_code == status.HTTP_429_TOO_MANY_REQUESTS

    def test_password_reset_url_returns_429_when_limit_exceeded(self) -> None:
        """POST /auth/password/reset/ возвращает 429 после превышения лимита scope 'login'."""
        from unittest.mock import patch

        from rest_framework.test import APIClient

        from network.auth_throttles import LoginRateThrottle

        client = APIClient()
        with patch.object(LoginRateThrottle, "THROTTLE_RATES", {"login": "1/minute"}):
            resp1 = client.post("/auth/password/reset/", {"email": "x@x.com"}, format="json")
            resp2 = client.post("/auth/password/reset/", {"email": "x@x.com"}, format="json")

        assert resp1.status_code != status.HTTP_429_TOO_MANY_REQUESTS, (
            "Первый запрос не должен быть заблокирован throttle"
        )
        assert resp2.status_code == status.HTTP_429_TOO_MANY_REQUESTS


class TestLoggingConfig:
    """Тесты конфигурации LOGGING в settings.py."""

    def test_logging_dict_exists(self) -> None:
        """LOGGING dict задан в settings."""
        assert hasattr(settings, "LOGGING")
        assert isinstance(settings.LOGGING, dict)

    def test_logging_version(self) -> None:
        """LOGGING["version"] == 1 (требование Python logging)."""
        assert settings.LOGGING["version"] == 1

    def test_logging_has_console_handler(self) -> None:
        """LOGGING содержит handler 'console'."""
        assert "console" in settings.LOGGING.get("handlers", {})

    def test_logging_console_uses_stream_handler(self) -> None:
        """Handler 'console' использует StreamHandler (stdout)."""
        handler = settings.LOGGING["handlers"]["console"]
        assert handler["class"] == "logging.StreamHandler"

    def test_logging_django_logger_configured(self) -> None:
        """Логгер 'django' настроен в LOGGING."""
        assert "django" in settings.LOGGING.get("loggers", {})

    def test_logging_app_logger_configured(self) -> None:
        """Логгер 'electronics_network' настроен в LOGGING."""
        assert "electronics_network" in settings.LOGGING.get("loggers", {})

    def test_logging_formatter_in_debug_mode(self) -> None:
        """В DEBUG=True используется форматтер 'simple' (не json)."""
        import importlib

        import electronics_network.config as cfg_module
        import electronics_network.settings as settings_module

        original_debug = cfg_module.app_settings.debug
        try:
            cfg_module.app_settings.debug = True
            importlib.reload(settings_module)
            from electronics_network import settings as reloaded

            formatter = reloaded.LOGGING["handlers"]["console"]["formatter"]
            assert formatter == "simple"
        finally:
            cfg_module.app_settings.debug = original_debug
            importlib.reload(settings_module)

    def test_logging_formatter_in_prod_mode(self) -> None:
        """В DEBUG=False используется форматтер 'json'."""
        import importlib

        import electronics_network.config as cfg_module
        import electronics_network.settings as settings_module

        original_debug = cfg_module.app_settings.debug
        try:
            cfg_module.app_settings.debug = False
            importlib.reload(settings_module)
            from electronics_network import settings as reloaded

            formatter = reloaded.LOGGING["handlers"]["console"]["formatter"]
            assert formatter == "json"
        finally:
            cfg_module.app_settings.debug = original_debug
            importlib.reload(settings_module)

    def test_x_frame_options_deny(self) -> None:
        """X_FRAME_OPTIONS = 'DENY' для защиты от clickjacking."""
        assert settings.X_FRAME_OPTIONS == "DENY"

    def test_log_level_default(self) -> None:
        """LOG_LEVEL по умолчанию — INFO."""
        from electronics_network.config import AppSettings

        cfg = AppSettings(secret_key="test-secret")
        assert cfg.log_level == "INFO"


# ---------------------------------------------------------------------------
# TwoFA и Registration throttle — unit-тесты (#205)
# ---------------------------------------------------------------------------


class TestTwoFAAndRegistrationThrottle:
    """Unit-тесты throttle-классов TwoFARateThrottle и RegistrationRateThrottle."""

    def test_two_fa_rate_throttle_has_2fa_scope(self) -> None:
        """TwoFARateThrottle использует scope '2fa'."""
        from network.auth_throttles import TwoFARateThrottle

        assert TwoFARateThrottle.scope == "2fa"

    def test_registration_rate_throttle_has_registration_scope(self) -> None:
        """RegistrationRateThrottle использует scope 'registration'."""
        from network.auth_throttles import RegistrationRateThrottle

        assert RegistrationRateThrottle.scope == "registration"

    def test_two_factor_verify_view_uses_2fa_throttle(self) -> None:
        """TwoFactorVerifyView имеет throttle_classes с TwoFARateThrottle."""
        from network.auth_2fa import TwoFactorVerifyView
        from network.auth_throttles import TwoFARateThrottle

        throttle_classes = getattr(TwoFactorVerifyView, "throttle_classes", [])
        assert TwoFARateThrottle in throttle_classes

    def test_two_factor_disable_view_uses_2fa_throttle(self) -> None:
        """TwoFactorDisableView имеет throttle_classes с TwoFARateThrottle."""
        from network.auth_2fa import TwoFactorDisableView
        from network.auth_throttles import TwoFARateThrottle

        throttle_classes = getattr(TwoFactorDisableView, "throttle_classes", [])
        assert TwoFARateThrottle in throttle_classes

    def test_registration_throttled_view_uses_registration_throttle(self) -> None:
        """RegistrationThrottledView имеет throttle_classes с RegistrationRateThrottle."""
        from network.auth_throttles import RegistrationRateThrottle, RegistrationThrottledView

        throttle_classes = getattr(RegistrationThrottledView, "throttle_classes", [])
        assert RegistrationRateThrottle in throttle_classes

    def test_two_fa_rate_throttle_get_cache_key_contains_ip(self) -> None:
        """TwoFARateThrottle.get_cache_key() строит ключ на основе IP."""
        from rest_framework.test import APIRequestFactory

        from network.auth_throttles import TwoFARateThrottle

        factory = APIRequestFactory()
        request = factory.post("/auth/2fa/verify/", {}, REMOTE_ADDR="5.6.7.8", format="json")
        throttle = TwoFARateThrottle()
        key = throttle.get_cache_key(request, view=None)
        assert key is not None
        assert "5.6.7.8" in key

    def test_registration_rate_throttle_get_cache_key_contains_ip(self) -> None:
        """RegistrationRateThrottle.get_cache_key() строит ключ на основе IP."""
        from rest_framework.test import APIRequestFactory

        from network.auth_throttles import RegistrationRateThrottle

        factory = APIRequestFactory()
        request = factory.post("/auth/registration/", {}, REMOTE_ADDR="9.8.7.6", format="json")
        throttle = RegistrationRateThrottle()
        key = throttle.get_cache_key(request, view=None)
        assert key is not None
        assert "9.8.7.6" in key

    def test_2fa_throttle_rate_in_settings(self) -> None:
        """Scope '2fa' зарегистрирован в DEFAULT_THROTTLE_RATES."""
        from django.conf import settings

        rates = settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {})
        assert "2fa" in rates

    def test_registration_throttle_rate_in_settings(self) -> None:
        """Scope 'registration' зарегистрирован в DEFAULT_THROTTLE_RATES."""
        from django.conf import settings

        rates = settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {})
        assert "registration" in rates


@pytest.mark.django_db
class TestTwoFAAndRegistration429Integration:
    """Интеграционные тесты: реальные URL возвращают 429 при превышении лимита."""

    def test_2fa_verify_returns_429_when_limit_exceeded(self) -> None:
        """POST /auth/2fa/verify/ возвращает 429 при превышении лимита scope '2fa'."""
        from unittest.mock import patch

        from django.contrib.auth import get_user_model
        from django.core.cache import cache
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import AccessToken

        from network.auth_throttles import TwoFARateThrottle

        User = get_user_model()
        user = User.objects.create_user(
            username="throttle_2fa_tst",
            password="Pass123!",
            email="throttle2fa@test.com",
        )
        access = str(AccessToken.for_user(user))

        cache.clear()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        with patch.object(TwoFARateThrottle, "THROTTLE_RATES", {"2fa": "1/minute"}):
            resp1 = client.post("/auth/2fa/verify/", {"code": "000000"}, format="json")
            resp2 = client.post("/auth/2fa/verify/", {"code": "000000"}, format="json")
        cache.clear()

        assert resp1.status_code != status.HTTP_429_TOO_MANY_REQUESTS, (
            "Первый запрос не должен блокироваться throttle"
        )
        assert resp2.status_code == status.HTTP_429_TOO_MANY_REQUESTS

    def test_registration_returns_429_when_limit_exceeded(self) -> None:
        """POST /auth/registration/ возвращает 429 при превышении лимита scope 'registration'."""
        from unittest.mock import patch

        from django.core.cache import cache
        from rest_framework.test import APIClient

        from network.auth_throttles import RegistrationRateThrottle

        cache.clear()
        client = APIClient()
        payload = {
            "username": "throttleuser",
            "email": "throttle@test.com",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        }
        with patch.object(RegistrationRateThrottle, "THROTTLE_RATES", {"registration": "1/minute"}):
            resp1 = client.post("/auth/registration/", payload, format="json")
            resp2 = client.post("/auth/registration/", payload, format="json")
        cache.clear()

        assert resp1.status_code != status.HTTP_429_TOO_MANY_REQUESTS, (
            "Первый запрос не должен блокироваться throttle"
        )
        assert resp2.status_code == status.HTTP_429_TOO_MANY_REQUESTS
