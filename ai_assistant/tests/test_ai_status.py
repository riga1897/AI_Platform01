"""
Тесты для AIStatusView (GET /api/v1/ai/status/) и поля key_configured в AIPingView.

AIStatusView:
- 401 для анонима
- 403 для не-администратора
- 200 для admin с корректными агрегатами (total_calls, error_calls, avg_latency_ms, total_cost_usd)
- Фильтрация по окну 24 часа (записи старше 24 ч не учитываются)

AIPingView — поле key_configured:
- true при заданных ключах, false при пустых
- Для всех четырёх провайдеров: openai, yandexgpt, gigachat, openai_compatible
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.models import AIInteraction
from ai_assistant.providers.base import LLMResponse

pytestmark = pytest.mark.django_db

STATUS_URL = "ai-status"
PING_URL = "ai-ping"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_admin(django_user_model, username: str = "admin_status"):
    return django_user_model.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="adminpass",
        is_staff=True,
        is_superuser=True,
    )


def _make_regular_user(django_user_model, username: str = "regular_status"):
    return django_user_model.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="userpass",
    )


def _create_interaction(
    *,
    provider: str = "openai",
    output: str = "ok",
    latency_ms: int = 100,
    cost_usd: Decimal = Decimal("0.001"),
    hours_ago: float = 1.0,
) -> AIInteraction:
    """Создать запись AIInteraction с нужным временем создания."""
    obj = AIInteraction.objects.create(
        provider=provider,
        input_messages=[{"role": "user", "content": "ping"}],
        output=output,
        latency_ms=latency_ms,
        cost_usd=cost_usd,
    )
    # Переставить created_at вручную (auto_now_add обходится через update).
    obj.created_at = timezone.now() - timedelta(hours=hours_ago)
    AIInteraction.objects.filter(pk=obj.pk).update(created_at=obj.created_at)
    return obj


def _mock_ping_provider(content: str = "pong") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(
        content=content,
        tokens_input=3,
        tokens_output=2,
    )
    return provider


# ---------------------------------------------------------------------------
# AIStatusView — permissions
# ---------------------------------------------------------------------------


class TestAIStatusViewPermissions:
    def test_anonymous_returns_401(self):
        client = APIClient()
        response = client.get(reverse(STATUS_URL))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_non_admin_returns_403(self, django_user_model):
        user = _make_regular_user(django_user_model, "nonadmin_perm")
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(reverse(STATUS_URL))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_admin_returns_200(self, django_user_model):
        admin = _make_admin(django_user_model)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert response.status_code == status.HTTP_200_OK


# ---------------------------------------------------------------------------
# AIStatusView — response structure
# ---------------------------------------------------------------------------


class TestAIStatusViewResponseStructure:
    def test_response_contains_all_expected_fields(self, django_user_model):
        admin = _make_admin(django_user_model, "admin_struct")
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert response.status_code == status.HTTP_200_OK
        for field in (
            "provider",
            "key_configured",
            "window_hours",
            "total_calls",
            "error_calls",
            "avg_latency_ms",
            "total_cost_usd",
        ):
            assert field in response.data, f"Поле '{field}' отсутствует в ответе"

    def test_window_hours_is_24(self, django_user_model):
        admin = _make_admin(django_user_model, "admin_window")
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert response.data["window_hours"] == 24

    def test_empty_db_returns_zero_aggregates(self, django_user_model):
        admin = _make_admin(django_user_model, "admin_zeros")
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert response.data["total_calls"] == 0
        assert response.data["error_calls"] == 0
        assert response.data["avg_latency_ms"] == 0
        assert Decimal(response.data["total_cost_usd"]) == Decimal("0")


# ---------------------------------------------------------------------------
# AIStatusView — aggregate calculations
# ---------------------------------------------------------------------------


class TestAIStatusViewAggregates:
    def test_total_calls_counts_all_interactions_in_window(self, django_user_model):
        admin = _make_admin(django_user_model, "admin_total")
        _create_interaction(hours_ago=1.0)
        _create_interaction(hours_ago=12.0)
        _create_interaction(hours_ago=23.9)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert response.data["total_calls"] == 3

    def test_error_calls_counts_interactions_with_empty_output(self, django_user_model):
        admin = _make_admin(django_user_model, "admin_errs")
        _create_interaction(output="ok", hours_ago=1.0)
        _create_interaction(output="", hours_ago=2.0)
        _create_interaction(output="", hours_ago=3.0)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert response.data["error_calls"] == 2

    def test_avg_latency_ms_is_correct(self, django_user_model):
        admin = _make_admin(django_user_model, "admin_latency")
        _create_interaction(latency_ms=100, hours_ago=1.0)
        _create_interaction(latency_ms=200, hours_ago=2.0)
        _create_interaction(latency_ms=300, hours_ago=3.0)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert response.data["avg_latency_ms"] == 200

    def test_total_cost_usd_is_correct(self, django_user_model):
        admin = _make_admin(django_user_model, "admin_cost")
        _create_interaction(cost_usd=Decimal("0.001"), hours_ago=1.0)
        _create_interaction(cost_usd=Decimal("0.002"), hours_ago=2.0)
        _create_interaction(cost_usd=Decimal("0.003"), hours_ago=3.0)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert Decimal(response.data["total_cost_usd"]) == pytest.approx(
            Decimal("0.006"), abs=Decimal("0.000001")
        )


# ---------------------------------------------------------------------------
# AIStatusView — 24-hour window filtering
# ---------------------------------------------------------------------------


class TestAIStatusView24HourWindow:
    def test_interactions_older_than_24h_excluded(self, django_user_model):
        admin = _make_admin(django_user_model, "admin_filter")
        _create_interaction(hours_ago=1.0)
        _create_interaction(hours_ago=23.9)
        _create_interaction(hours_ago=24.1)
        _create_interaction(hours_ago=48.0)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert response.data["total_calls"] == 2

    def test_old_errors_not_counted_in_error_calls(self, django_user_model):
        admin = _make_admin(django_user_model, "admin_olderr")
        _create_interaction(output="", hours_ago=1.0)
        _create_interaction(output="", hours_ago=25.0)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert response.data["error_calls"] == 1

    def test_old_costs_excluded_from_total_cost(self, django_user_model):
        admin = _make_admin(django_user_model, "admin_oldcost")
        _create_interaction(cost_usd=Decimal("0.010"), hours_ago=1.0)
        _create_interaction(cost_usd=Decimal("9.999"), hours_ago=25.0)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(reverse(STATUS_URL))
        assert Decimal(response.data["total_cost_usd"]) == pytest.approx(
            Decimal("0.010"), abs=Decimal("0.000001")
        )


# ---------------------------------------------------------------------------
# AIPingView — поле key_configured
# ---------------------------------------------------------------------------


class TestAIPingKeyConfigured:
    """Проверяет поле key_configured в ответе AIPingView для всех провайдеров."""

    def _get_ping_response(self, django_user_model, username: str, settings_patch: dict):
        user = django_user_model.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="pass",
        )
        client = APIClient()
        client.force_authenticate(user=user)
        with (
            patch("ai_assistant.views.get_llm_provider", return_value=_mock_ping_provider()),
            patch("ai_assistant.views.app_settings") as mock_settings,
        ):
            for attr, val in settings_patch.items():
                setattr(mock_settings, attr, val)
            response = client.get(reverse(PING_URL))
        return response

    # openai ----------------------------------------------------------------

    def test_openai_key_configured_true_when_key_set(self, django_user_model):
        response = self._get_ping_response(
            django_user_model,
            "ping_openai_true",
            {
                "ai_provider": "openai",
                "openai_api_key": "sk-real-key",
                "yandex_api_key": "",
                "yandex_folder_id": "",
                "gigachat_credentials": "",
                "local_llm_base_url": "",
            },
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["key_configured"] is True

    def test_openai_key_configured_false_when_key_empty(self, django_user_model):
        response = self._get_ping_response(
            django_user_model,
            "ping_openai_false",
            {
                "ai_provider": "openai",
                "openai_api_key": "",
                "yandex_api_key": "",
                "yandex_folder_id": "",
                "gigachat_credentials": "",
                "local_llm_base_url": "",
            },
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["key_configured"] is False

    # yandexgpt ------------------------------------------------------------

    def test_yandexgpt_key_configured_true_when_both_set(self, django_user_model):
        response = self._get_ping_response(
            django_user_model,
            "ping_yandex_true",
            {
                "ai_provider": "yandexgpt",
                "openai_api_key": "",
                "yandex_api_key": "api-key-123",
                "yandex_folder_id": "folder-abc",
                "gigachat_credentials": "",
                "local_llm_base_url": "",
            },
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["key_configured"] is True

    def test_yandexgpt_key_configured_false_when_folder_missing(self, django_user_model):
        response = self._get_ping_response(
            django_user_model,
            "ping_yandex_false",
            {
                "ai_provider": "yandexgpt",
                "openai_api_key": "",
                "yandex_api_key": "api-key-123",
                "yandex_folder_id": "",
                "gigachat_credentials": "",
                "local_llm_base_url": "",
            },
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["key_configured"] is False

    def test_yandexgpt_key_configured_false_when_api_key_missing(self, django_user_model):
        response = self._get_ping_response(
            django_user_model,
            "ping_yandex_false2",
            {
                "ai_provider": "yandexgpt",
                "openai_api_key": "",
                "yandex_api_key": "",
                "yandex_folder_id": "folder-abc",
                "gigachat_credentials": "",
                "local_llm_base_url": "",
            },
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["key_configured"] is False

    # gigachat -------------------------------------------------------------

    def test_gigachat_key_configured_true_when_credentials_set(self, django_user_model):
        response = self._get_ping_response(
            django_user_model,
            "ping_gigachat_true",
            {
                "ai_provider": "gigachat",
                "openai_api_key": "",
                "yandex_api_key": "",
                "yandex_folder_id": "",
                "gigachat_credentials": "cred-xyz",
                "local_llm_base_url": "",
            },
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["key_configured"] is True

    def test_gigachat_key_configured_false_when_credentials_empty(self, django_user_model):
        response = self._get_ping_response(
            django_user_model,
            "ping_gigachat_false",
            {
                "ai_provider": "gigachat",
                "openai_api_key": "",
                "yandex_api_key": "",
                "yandex_folder_id": "",
                "gigachat_credentials": "",
                "local_llm_base_url": "",
            },
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["key_configured"] is False

    # openai_compatible ----------------------------------------------------

    def test_openai_compatible_key_configured_true_when_base_url_set(self, django_user_model):
        response = self._get_ping_response(
            django_user_model,
            "ping_compat_true",
            {
                "ai_provider": "openai_compatible",
                "openai_api_key": "",
                "yandex_api_key": "",
                "yandex_folder_id": "",
                "gigachat_credentials": "",
                "local_llm_base_url": "http://localhost:1234/v1",
            },
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["key_configured"] is True

    def test_openai_compatible_key_configured_false_when_base_url_empty(self, django_user_model):
        response = self._get_ping_response(
            django_user_model,
            "ping_compat_false",
            {
                "ai_provider": "openai_compatible",
                "openai_api_key": "",
                "yandex_api_key": "",
                "yandex_folder_id": "",
                "gigachat_credentials": "",
                "local_llm_base_url": "",
            },
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["key_configured"] is False
