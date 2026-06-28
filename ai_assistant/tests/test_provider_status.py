"""
Тесты для GET /api/v1/ai/provider-status/
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.providers.base import LLMResponse
from ai_assistant.views import _PROVIDER_STATUS_CACHE_KEY
from network.models import UserProfile

pytestmark = pytest.mark.django_db

URL = "ai-provider-status"


@pytest.fixture(autouse=True)
def clear_provider_status_cache():
    cache.clear()
    yield
    cache.clear()


def _mock_provider(content: str = "pong") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(content=content, tokens_input=1, tokens_output=1)
    return provider


def _make_staff_user(django_user_model, username: str = "staff_ps"):
    return django_user_model.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="pw",
        is_staff=True,
    )


def _make_plain_user(django_user_model, username: str = "plain_ps"):
    return django_user_model.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="pw",
    )


class TestAIProviderStatusPermissions:
    def test_unauthenticated_returns_401(self):
        client = APIClient()
        response = client.get(reverse(URL))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_plain_user_returns_403(self, django_user_model):
        user = _make_plain_user(django_user_model)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(reverse(URL))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_staff_user_returns_200(self, django_user_model):
        user = _make_staff_user(django_user_model)
        client = APIClient()
        client.force_authenticate(user=user)
        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()):
            response = client.get(reverse(URL))
        assert response.status_code == status.HTTP_200_OK


class TestAIProviderStatusResponse:
    def test_reachable_true_when_chat_succeeds(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_r1")
        client = APIClient()
        client.force_authenticate(user=user)
        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider("pong")):
            response = client.get(reverse(URL))
        data = response.data
        assert data["reachable"] is True
        assert isinstance(data["latency_ms"], int)
        assert data["latency_ms"] >= 0

    def test_reachable_false_when_chat_raises(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_r2")
        client = APIClient()
        client.force_authenticate(user=user)
        broken = MagicMock()
        broken.chat.side_effect = Exception("connection refused")
        with patch("ai_assistant.views.get_llm_provider", return_value=broken):
            response = client.get(reverse(URL))
        data = response.data
        assert response.status_code == status.HTTP_200_OK
        assert data["reachable"] is False
        assert data["latency_ms"] is None

    def test_response_contains_expected_fields(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_r3")
        client = APIClient()
        client.force_authenticate(user=user)
        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()):
            response = client.get(reverse(URL))
        data = response.data
        for field in ("provider", "base_url", "model", "reachable", "latency_ms"):
            assert field in data, f"Missing field: {field}"

    def test_provider_field_matches_settings(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_r4")
        client = APIClient()
        client.force_authenticate(user=user)
        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()):
            response = client.get(reverse(URL))
        from electronics_network.config import app_settings

        assert response.data["provider"] == app_settings.ai_provider

    def test_employee_user_returns_200(self, django_user_model):
        user = _make_plain_user(django_user_model, "emp_ps")
        profile = user.profile
        profile.account_type = UserProfile.AccountType.EMPLOYEE
        profile.save()
        client = APIClient()
        client.force_authenticate(user=user)
        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()):
            response = client.get(reverse(URL))
        assert response.status_code == status.HTTP_200_OK

    def test_warning_field_present_in_response(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_r5")
        client = APIClient()
        client.force_authenticate(user=user)
        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()):
            response = client.get(reverse(URL))
        assert "warning" in response.data


class TestAIProviderStatusCaching:
    """Cache hit / miss behaviour for AIProviderStatusView."""

    def test_cache_miss_calls_provider(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_c1")
        client = APIClient()
        client.force_authenticate(user=user)
        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()) as mock_get:
            response = client.get(reverse(URL))
        assert response.status_code == status.HTTP_200_OK
        mock_get.assert_called_once()

    def test_cache_hit_skips_provider(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_c2")
        client = APIClient()
        client.force_authenticate(user=user)
        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()) as mock_get:
            client.get(reverse(URL))
            client.get(reverse(URL))
        assert mock_get.call_count == 1

    def test_cache_hit_returns_same_data(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_c3")
        client = APIClient()
        client.force_authenticate(user=user)
        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()):
            first = client.get(reverse(URL))
            second = client.get(reverse(URL))
        assert second.status_code == status.HTTP_200_OK
        assert second.data["provider"] == first.data["provider"]
        assert second.data["reachable"] == first.data["reachable"]
        assert second.data["latency_ms"] == first.data["latency_ms"]

    def test_cache_populated_after_miss(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_c4")
        client = APIClient()
        client.force_authenticate(user=user)
        assert cache.get(_PROVIDER_STATUS_CACHE_KEY) is None
        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()):
            client.get(reverse(URL))
        assert cache.get(_PROVIDER_STATUS_CACHE_KEY) is not None

    def test_cache_disabled_when_ttl_zero(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_c5")
        client = APIClient()
        client.force_authenticate(user=user)
        with (
            patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()) as mock_get,
            patch("ai_assistant.views.app_settings") as mock_settings,
        ):
            mock_settings.ai_provider = "openai"
            mock_settings.ai_provider_status_cache_ttl = 0
            mock_settings.local_llm_api_key = ""
            mock_settings.local_llm_base_url = ""
            client.get(reverse(URL))
            client.get(reverse(URL))
        assert mock_get.call_count == 2


class TestAIProviderStatusPlaceholderWarning:
    """Provider-status endpoint surfaces a warning when the placeholder API key is used."""

    def test_warning_is_none_for_non_openai_compatible_provider(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_w1")
        client = APIClient()
        client.force_authenticate(user=user)
        with (
            patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()),
            patch("ai_assistant.views.app_settings") as mock_settings,
        ):
            mock_settings.ai_provider = "openai"
            mock_settings.ai_provider_status_cache_ttl = 60
            mock_settings.local_llm_api_key = "lm-studio"
            mock_settings.local_llm_base_url = "https://api.groq.com/openai/v1"
            response = client.get(reverse(URL))
        assert response.data["warning"] is None

    def test_warning_is_none_when_real_key_set_with_remote_url(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_w2")
        client = APIClient()
        client.force_authenticate(user=user)
        with (
            patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()),
            patch("ai_assistant.views.app_settings") as mock_settings,
        ):
            mock_settings.ai_provider = "openai_compatible"
            mock_settings.ai_provider_status_cache_ttl = 60
            mock_settings.local_llm_api_key = "gsk_real_key_12345"
            mock_settings.local_llm_base_url = "https://api.groq.com/openai/v1"
            response = client.get(reverse(URL))
        assert response.data["warning"] is None

    def test_warning_is_none_when_placeholder_key_with_localhost(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_w3")
        client = APIClient()
        client.force_authenticate(user=user)
        with (
            patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()),
            patch("ai_assistant.views.app_settings") as mock_settings,
        ):
            mock_settings.ai_provider = "openai_compatible"
            mock_settings.ai_provider_status_cache_ttl = 60
            mock_settings.local_llm_api_key = "lm-studio"
            mock_settings.local_llm_base_url = "http://localhost:1234/v1"
            response = client.get(reverse(URL))
        assert response.data["warning"] is None

    def test_warning_returned_when_placeholder_key_with_remote_url(self, django_user_model):
        user = _make_staff_user(django_user_model, "staff_w4")
        client = APIClient()
        client.force_authenticate(user=user)
        with (
            patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()),
            patch("ai_assistant.views.app_settings") as mock_settings,
        ):
            mock_settings.ai_provider = "openai_compatible"
            mock_settings.ai_provider_status_cache_ttl = 60
            mock_settings.local_llm_api_key = "lm-studio"
            mock_settings.local_llm_base_url = "https://api.groq.com/openai/v1"
            response = client.get(reverse(URL))
        assert response.data["warning"] is not None
        assert "lm-studio" in response.data["warning"]
        assert "LOCAL_LLM_API_KEY" in response.data["warning"]
