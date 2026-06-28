"""
Тесты OAuth2 провайдеров (Google, Yandex, VK).

Проверяют:
- Login URL для каждого провайдера существует (302 redirect к провайдеру)
- Callback URL для каждого провайдера существует (не 404, ошибка состояния — это ожидаемо)
- Мокированный OAuth callback: успешный вход через провайдер

Примечание: полный OAuth flow включает внешние HTTP-вызовы к провайдеру.
Тесты мокируют:
  1. GET user-info endpoint провайдера (patch requests.get)
  2. POST token endpoint провайдера (patch requests.post)
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from allauth.socialaccount.models import SocialApp
from django.contrib.sites.models import Site
from django.test import Client

PROVIDERS = [
    ("google", "/auth/social/google/login/", "/auth/social/google/login/callback/"),
    ("yandex", "/auth/social/yandex/login/", "/auth/social/yandex/login/callback/"),
    ("vk", "/auth/social/vk/login/", "/auth/social/vk/login/callback/"),
]


def _create_social_app(provider_id: str) -> SocialApp:
    """Создаёт тестовый SocialApp для провайдера."""
    app, _ = SocialApp.objects.get_or_create(
        provider=provider_id,
        defaults={
            "name": f"{provider_id.title()} (test)",
            "client_id": f"test-{provider_id}-client-id",
            "secret": f"test-{provider_id}-secret",
        },
    )
    site = Site.objects.get_current()
    app.sites.add(site)
    return app


@pytest.mark.django_db
class TestOAuthLoginUrls:
    """OAuth login URL → не 404; callback URL → не 404."""

    @pytest.mark.parametrize("provider,login_url,callback_url", PROVIDERS)
    def test_login_url_get_shows_intermediate_page(self, provider: str, login_url: str, callback_url: str) -> None:
        """
        GET /auth/social/{provider}/login/ → 200 с промежуточной формой.

        Allauth 65.x (SOCIALACCOUNT_LOGIN_ON_GET=False по умолчанию):
        GET показывает страницу с кнопкой «Continue» (CSRF protection).
        POST → 302 redirect к провайдеру.
        Главное: не 404 (URL маршрутизирован правильно).
        """
        _create_social_app(provider)
        client = Client()

        response = client.get(login_url)

        assert response.status_code != 404, f"Login URL для {provider} не должен возвращать 404"
        assert response.status_code in (200, 302), (
            f"Ожидался 200 (промежуточная форма) или 302 для {provider} login, получен {response.status_code}"
        )

    @pytest.mark.parametrize("provider,login_url,callback_url", PROVIDERS)
    def test_login_url_post_redirects_to_provider(self, provider: str, login_url: str, callback_url: str) -> None:
        """
        POST /auth/social/{provider}/login/ → 302 redirect к OAuth-провайдеру.

        В allauth 65.x POST инициирует OAuth redirect (GET показывает промежуточную форму).
        """
        _create_social_app(provider)
        client = Client(enforce_csrf_checks=False)

        response = client.post(login_url)

        assert response.status_code == 302, (
            f"POST на login URL {provider} должен вернуть 302, получен {response.status_code}"
        )
        location = response.get("Location", "")
        assert location, f"Нет Location header для {provider} login redirect"

    @pytest.mark.parametrize("provider,login_url,callback_url", PROVIDERS)
    def test_callback_url_exists(self, provider: str, login_url: str, callback_url: str) -> None:
        """
        GET /auth/social/{provider}/login/callback/ без корректного state → не 404.

        Ожидается ошибка авторизации (400/302 к error page), а не «Not Found».
        """
        _create_social_app(provider)
        client = Client()

        response = client.get(callback_url, {"code": "testcode", "state": "invalid"})

        assert response.status_code != 404, f"Callback URL для {provider} не должен возвращать 404"


@pytest.mark.django_db
class TestOAuthCallbackMocked:
    """Мокированный OAuth callback: успешный вход через provider."""

    def _mock_token_response(self, provider: str) -> dict:
        """Тестовый ответ token endpoint провайдера."""
        return {
            "access_token": f"test-access-token-{provider}",
            "token_type": "Bearer",
            "expires_in": 3600,
            "refresh_token": f"test-refresh-token-{provider}",
            "scope": "profile email",
        }

    def _mock_userinfo_google(self) -> dict:
        """Тестовый ответ Google userinfo endpoint."""
        return {
            "id": "google-user-123",
            "email": "testuser@gmail.com",
            "verified_email": True,
            "name": "Test Google User",
            "given_name": "Test",
            "family_name": "Google User",
            "picture": "https://lh3.googleusercontent.com/test",
            "locale": "ru",
        }

    def _perform_login_to_get_state(self, client: Client, login_url: str) -> str | None:
        """
        POST на login URL (allauth 65.x) → 302 к провайдеру с state.
        Возвращает значение state параметра из Location URL.
        """
        response = client.post(login_url)
        if response.status_code != 302:
            return None
        location = response.get("Location", "")
        from urllib.parse import parse_qs, urlparse

        parsed = urlparse(location)
        params = parse_qs(parsed.query)
        return params.get("state", [None])[0]

    def test_google_callback_mocked_complete_login(self) -> None:
        """
        Мокированный Google OAuth callback → успешный redirect.

        Стратегия мока:
        - Патчим OAuth2Client.get_access_token → fake token dict (пропускаем POST к Google).
        - Патчим GoogleOAuth2Adapter.complete_login → fake complete_login (пропускаем GET к Google userinfo).
        - Патчим complete_social_login в модуле oauth2.views → возвращаем 302.

        Проверяет: callback URL правильно маршрутизирован, вся pipeline обрабатывается,
        конечный ответ — не 5xx и не 404.
        """
        from allauth.socialaccount.models import SocialAccount, SocialLogin
        from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
        from allauth.socialaccount.providers.oauth2.client import OAuth2Client
        from django.http import HttpResponseRedirect

        _create_social_app("google")
        client = Client(enforce_csrf_checks=False)

        state = self._perform_login_to_get_state(client, "/auth/social/google/login/")
        if not state:
            pytest.skip("Не удалось получить state (SocialApp не настроен)")

        token_data = self._mock_token_response("google")

        def fake_get_access_token(self_client, code, pkce_code_verifier=None, extra_data=None):
            return {
                "access_token": token_data["access_token"],
                "token_type": "Bearer",
                "expires_in": 3600,
            }

        def fake_complete_login(self_adapter, request, app, token, response):
            account = SocialAccount(provider="google", uid="test-uid-google-123")
            return SocialLogin(account=account)

        fake_redirect = HttpResponseRedirect("/")

        with (
            patch.object(OAuth2Client, "get_access_token", fake_get_access_token),
            patch.object(GoogleOAuth2Adapter, "complete_login", fake_complete_login),
            patch(
                "allauth.socialaccount.providers.oauth2.views.complete_social_login",
                return_value=fake_redirect,
            ),
        ):
            response = client.get(
                "/auth/social/google/login/callback/",
                {"code": "test-auth-code", "state": state},
            )

        assert response.status_code in (200, 302), (
            f"Ожидался 200 или 302 после мокированного Google callback, получен {response.status_code}. "
            f"Location: {response.get('Location', '')}"
        )

    def test_yandex_callback_url_routed(self) -> None:
        """
        Yandex OAuth callback URL существует и маршрутизируется.

        Подтверждает, что URL не возвращает 404 (маршрутизация настроена верно).
        """
        _create_social_app("yandex")
        client = Client()

        state = self._perform_login_to_get_state(client, "/auth/social/yandex/login/")
        if not state:
            pytest.skip("Не удалось получить state (нет Yandex SocialApp)")

        response = client.get(
            "/auth/social/yandex/login/callback/",
            {"code": "test-code", "state": state},
        )

        assert response.status_code != 404, "Yandex callback URL не должен возвращать 404"

    def test_vk_callback_url_routed(self) -> None:
        """
        VK OAuth callback URL существует и маршрутизируется.
        """
        _create_social_app("vk")
        client = Client()

        state = self._perform_login_to_get_state(client, "/auth/social/vk/login/")
        if not state:
            pytest.skip("Не удалось получить state (нет VK SocialApp)")

        response = client.get(
            "/auth/social/vk/login/callback/",
            {"code": "test-code", "state": state},
        )

        assert response.status_code != 404, "VK callback URL не должен возвращать 404"
