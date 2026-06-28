"""
Тесты для /api/v1/ai/ping/, /api/v1/ai/history/ и AIInteractionAdmin.
"""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.admin.sites import AdminSite
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.admin import AIInteractionAdmin
from ai_assistant.models import AIInteraction
from ai_assistant.providers.base import LLMResponse

pytestmark = pytest.mark.django_db


def _mock_provider(content: str = "pong", tokens_in: int = 3, tokens_out: int = 2) -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(
        content=content,
        tokens_input=tokens_in,
        tokens_output=tokens_out,
    )
    return provider


# ---------------------------------------------------------------------------
# AIPingView
# ---------------------------------------------------------------------------


class TestAIPingView:
    def test_unauthenticated_returns_401(self):
        client = APIClient()
        url = reverse("ai-ping")
        response = client.get(url)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_authenticated_returns_200(self, django_user_model):
        user = django_user_model.objects.create_user(
            username="pinguser",
            email="pinguser@example.com",
            password="pass",
        )
        client = APIClient()
        client.force_authenticate(user=user)
        url = reverse("ai-ping")

        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider("pong")):
            response = client.get(url)

        assert response.status_code == status.HTTP_200_OK
        data = response.data
        assert "provider" in data
        assert "response" in data
        assert data["response"] == "pong"
        assert data["tokens_input"] == 3
        assert data["tokens_output"] == 2
        assert "latency_ms" in data

    def test_interaction_saved_to_db(self, django_user_model):
        user = django_user_model.objects.create_user(
            username="pinguser2",
            email="pinguser2@example.com",
            password="pass",
        )
        client = APIClient()
        client.force_authenticate(user=user)
        url = reverse("ai-ping")

        provider = _mock_provider("saved")
        provider.chat.return_value = LLMResponse(
            content="saved",
            tokens_input=5,
            tokens_output=3,
            cost_usd=0.0005,
        )
        with patch("ai_assistant.views.get_llm_provider", return_value=provider):
            response = client.get(url)

        assert response.status_code == status.HTTP_200_OK
        interaction = AIInteraction.objects.filter(user=user).first()
        assert interaction is not None
        assert interaction.output == "saved"
        assert interaction.user == user
        assert float(interaction.cost_usd) == pytest.approx(0.0005, rel=1e-4)

    def test_provider_field_in_response(self, django_user_model):
        user = django_user_model.objects.create_user(
            username="pinguser3",
            email="pinguser3@example.com",
            password="pass",
        )
        client = APIClient()
        client.force_authenticate(user=user)
        url = reverse("ai-ping")

        with patch("ai_assistant.views.get_llm_provider", return_value=_mock_provider()):
            response = client.get(url)

        from electronics_network.config import app_settings

        assert response.data["provider"] == app_settings.ai_provider


# ---------------------------------------------------------------------------
# AIHistoryView
# ---------------------------------------------------------------------------


class TestAIHistoryView:
    url = "/api/v1/ai/history/"

    def _make_admin(self, django_user_model):
        return django_user_model.objects.create_user(
            username="historyadmin",
            email="historyadmin@example.com",
            password="pass",
            is_staff=True,
        )

    def _make_regular(self, django_user_model):
        return django_user_model.objects.create_user(
            username="historyuser",
            email="historyuser@example.com",
            password="pass",
        )

    def test_unauthenticated_returns_401(self):
        client = APIClient()
        response = client.get(self.url)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_non_admin_returns_403(self, django_user_model):
        user = self._make_regular(django_user_model)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(self.url)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_admin_returns_200_with_days_key(self, django_user_model):
        admin = self._make_admin(django_user_model)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(self.url)
        assert response.status_code == status.HTTP_200_OK
        assert "days" in response.data

    def test_always_returns_exactly_7_days(self, django_user_model):
        admin = self._make_admin(django_user_model)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(self.url)
        assert len(response.data["days"]) == 7

    def test_zero_fill_days_with_no_interactions(self, django_user_model):
        admin = self._make_admin(django_user_model)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(self.url)
        for day in response.data["days"]:
            assert day["total_calls"] == 0
            assert day["error_calls"] == 0

    def test_counts_interactions_in_window(self, django_user_model):
        admin = self._make_admin(django_user_model)
        now = timezone.now()
        yesterday_dt = now - timedelta(days=1)
        obj1 = AIInteraction.objects.create(provider="openai", input_messages=[], output="ok")
        obj2 = AIInteraction.objects.create(provider="openai", input_messages=[], output="")
        AIInteraction.objects.filter(pk__in=[obj1.pk, obj2.pk]).update(created_at=yesterday_dt)

        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(self.url)
        assert response.status_code == status.HTTP_200_OK
        yesterday = yesterday_dt.date().isoformat()
        day = next(d for d in response.data["days"] if d["date"] == yesterday)
        assert day["total_calls"] == 2
        assert day["error_calls"] == 1

    def test_old_interactions_excluded(self, django_user_model):
        admin = self._make_admin(django_user_model)
        obj = AIInteraction.objects.create(provider="openai", input_messages=[], output="old")
        AIInteraction.objects.filter(pk=obj.pk).update(created_at=timezone.now() - timedelta(days=10))
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(self.url)
        total = sum(d["total_calls"] for d in response.data["days"])
        assert total == 0

    def test_days_ordered_oldest_to_newest(self, django_user_model):
        admin = self._make_admin(django_user_model)
        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.get(self.url)
        dates = [d["date"] for d in response.data["days"]]
        assert dates == sorted(dates)


# ---------------------------------------------------------------------------
# AIInteractionAdmin
# ---------------------------------------------------------------------------


class TestAIInteractionAdmin:
    def setup_method(self):
        self.site = AdminSite()
        self.admin = AIInteractionAdmin(AIInteraction, self.site)

    def test_has_add_permission_false(self):
        request = MagicMock()
        assert self.admin.has_add_permission(request) is False

    def test_has_change_permission_false(self):
        request = MagicMock()
        assert self.admin.has_change_permission(request) is False

    def test_has_change_permission_with_obj_false(self):
        request = MagicMock()
        obj = MagicMock()
        assert self.admin.has_change_permission(request, obj=obj) is False

    def test_readonly_fields_complete(self):
        expected = {
            "provider",
            "input_messages",
            "output",
            "tokens_input",
            "tokens_output",
            "cost_usd",
            "latency_ms",
            "user",
            "session_id",
            "created_at",
        }
        assert set(self.admin.readonly_fields) == expected
