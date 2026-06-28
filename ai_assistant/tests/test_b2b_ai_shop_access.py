"""
Tests verifying that B2B users without an active (or absent) organisation can
access all AI Shop endpoints without receiving a 403.

Covers:
- AIPingView          GET  /api/v1/ai/ping/
- AIChatView          POST /api/v1/ai/chat/
- ShoppingAdviceView  POST /api/v1/ai/shopping-advice/
- ParseProductUrlView POST /api/v1/ai/parse-product-url/
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.providers.base import LLMResponse
from network.models import Organization, UserProfile

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _llm_mock(content: str = "ok") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(
        content=content,
        tokens_input=1,
        tokens_output=1,
    )
    return provider


def _make_b2b_user(django_user_model, username: str, org: Organization | None = None):
    """Create a B2B user and optionally link them to an organisation."""
    user = django_user_model.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="pw",
    )
    profile = user.profile
    profile.account_type = UserProfile.AccountType.B2B
    if org is not None:
        profile.organization = org
    profile.save()
    return user


def _make_inactive_org() -> Organization:
    """Create an Organisation that is explicitly marked inactive."""
    return Organization.objects.create(
        name="Inactive Corp",
        inn="9876543210",
        kpp="987654321",
        legal_address="Москва, ул. Тестовая, 1",
        contact_person="Петров П.П.",
        contact_email="inactive@corp.com",
        contact_phone="+7-800-000-00-01",
        is_active=False,
    )


def _client(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


# ---------------------------------------------------------------------------
# AIPingView  (GET /api/v1/ai/ping/)
# ---------------------------------------------------------------------------


class TestAIPingViewB2BAccess:
    """B2B users must reach AIPingView regardless of org status."""

    def test_b2b_with_inactive_org_returns_200(self, django_user_model):
        org = _make_inactive_org()
        user = _make_b2b_user(django_user_model, "ping_b2b_inactive", org=org)
        with patch("ai_assistant.views.get_llm_provider", return_value=_llm_mock("pong")):
            response = _client(user).get(reverse("ai-ping"))
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_b2b_without_org_returns_200(self, django_user_model):
        user = _make_b2b_user(django_user_model, "ping_b2b_noorg")
        with patch("ai_assistant.views.get_llm_provider", return_value=_llm_mock("pong")):
            response = _client(user).get(reverse("ai-ping"))
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_unauthenticated_returns_401(self):
        response = APIClient().get(reverse("ai-ping"))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


# ---------------------------------------------------------------------------
# AIChatView  (POST /api/v1/ai/chat/)
# ---------------------------------------------------------------------------


class TestAIChatViewB2BAccess:
    """B2B users must reach AIChatView regardless of org status."""

    _payload = {"message": "Привет", "history": [], "context": "general"}

    def test_b2b_with_inactive_org_returns_200(self, django_user_model):
        org = _make_inactive_org()
        user = _make_b2b_user(django_user_model, "chat_b2b_inactive", org=org)
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_llm_mock("Привет!"),
        ):
            response = _client(user).post(
                reverse("ai-chat"), data=self._payload, format="json"
            )
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_b2b_without_org_returns_200(self, django_user_model):
        user = _make_b2b_user(django_user_model, "chat_b2b_noorg")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_llm_mock("Привет!"),
        ):
            response = _client(user).post(
                reverse("ai-chat"), data=self._payload, format="json"
            )
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_unauthenticated_returns_401(self):
        response = APIClient().post(
            reverse("ai-chat"), data=self._payload, format="json"
        )
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


# ---------------------------------------------------------------------------
# ShoppingAdviceView  (POST /api/v1/ai/shopping-advice/)
# ---------------------------------------------------------------------------


class TestShoppingAdviceViewB2BAccess:
    """B2B users must reach ShoppingAdviceView regardless of org status."""

    _payload: dict = {}

    def test_b2b_with_inactive_org_returns_200(self, django_user_model):
        org = _make_inactive_org()
        user = _make_b2b_user(django_user_model, "advice_b2b_inactive", org=org)
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_llm_mock("Совет"),
        ):
            response = _client(user).post(
                reverse("ai-shopping-advice"), data=self._payload, format="json"
            )
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_b2b_without_org_returns_200(self, django_user_model):
        user = _make_b2b_user(django_user_model, "advice_b2b_noorg")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_llm_mock("Совет"),
        ):
            response = _client(user).post(
                reverse("ai-shopping-advice"), data=self._payload, format="json"
            )
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_unauthenticated_returns_401(self):
        response = APIClient().post(
            reverse("ai-shopping-advice"), data=self._payload, format="json"
        )
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


# ---------------------------------------------------------------------------
# ParseProductUrlView  (POST /api/v1/ai/parse-product-url/)
# ---------------------------------------------------------------------------


_FAKE_META = {
    "title": "Test Product",
    "og:price:amount": "9999",
    "og:description": "A great product",
}

_FAKE_PARSED = {
    "name": "Test Product",
    "price": "9999",
    "notes": "A great product",
    "url": "https://example.com/product",
    "confidence": "high",
}


class TestParseProductUrlViewB2BAccess:
    """B2B users must reach ParseProductUrlView regardless of org status."""

    _url = "https://example.com/product"

    def _post(self, client: APIClient):
        with patch(
            "ai_assistant.views_shopping._scrape_meta",
            return_value=_FAKE_META,
        ), patch(
            "ai_assistant.views_shopping._parse_product_with_llm",
            return_value=_FAKE_PARSED,
        ):
            return client.post(
                reverse("ai-parse-product-url"),
                data={"url": self._url},
                format="json",
            )

    def test_b2b_with_inactive_org_returns_200(self, django_user_model):
        org = _make_inactive_org()
        user = _make_b2b_user(django_user_model, "parse_b2b_inactive", org=org)
        response = self._post(_client(user))
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_b2b_without_org_returns_200(self, django_user_model):
        user = _make_b2b_user(django_user_model, "parse_b2b_noorg")
        response = self._post(_client(user))
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_unauthenticated_returns_401(self):
        response = self._post(APIClient())
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
