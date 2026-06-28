"""
Contract tests for POST /api/v1/ai/generate-product-description/

These tests verify that the request payload accepted by the backend matches
what the frontend sends.  The bug fixed in task #202 (frontend sending
`product_name` instead of `name`) would have been caught immediately by the
test_wrong_field_name_returns_400 case below.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.providers.base import LLMResponse

pytestmark = pytest.mark.django_db

_URL_NAME = "ai-generate-product-description"

_VALID_PAYLOAD: dict = {
    "name": "Смартфон XYZ Pro",
    "brand": "TechBrand",
    "model": "XYZ-2024",
    "category": "Смартфоны",
    "characteristics": '6.7" AMOLED, 12GB RAM, 256GB, 5000 mAh',
    "language": "ru",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _llm_mock(content: str = "Отличный смартфон.") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(
        content=content,
        tokens_input=10,
        tokens_output=20,
    )
    return provider


def _make_user(django_user_model, username: str):
    """Create a plain authenticated user (IsAuthenticatedOrgActive allows any active user)."""
    return django_user_model.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="pw",
    )


def _authed_client(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


# ---------------------------------------------------------------------------
# Authentication guard
# ---------------------------------------------------------------------------


class TestGenerateProductDescriptionAuth:
    def test_unauthenticated_returns_401(self):
        url = reverse(_URL_NAME)
        response = APIClient().post(url, data=_VALID_PAYLOAD, format="json")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


# ---------------------------------------------------------------------------
# Valid requests — 200 OK
# ---------------------------------------------------------------------------


class TestGenerateProductDescriptionValidRequests:
    """All required + optional fields sent correctly → 200 with description."""

    def test_full_payload_returns_200(self, django_user_model):
        user = _make_user(django_user_model, "gpd_full")
        url = reverse(_URL_NAME)
        with patch(
            "ai_assistant.views_b2b.get_llm_provider",
            return_value=_llm_mock("Полное описание."),
        ):
            response = _authed_client(user).post(url, data=_VALID_PAYLOAD, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["description"] == "Полное описание."
        assert "provider" in response.data
        assert "latency_ms" in response.data

    def test_only_required_name_field_returns_200(self, django_user_model):
        """Minimal payload — only `name` is required; all other fields are optional."""
        user = _make_user(django_user_model, "gpd_minimal")
        url = reverse(_URL_NAME)
        with patch(
            "ai_assistant.views_b2b.get_llm_provider",
            return_value=_llm_mock("Краткое описание."),
        ):
            response = _authed_client(user).post(
                url, data={"name": "Ноутбук Basic"}, format="json"
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert "description" in response.data

    def test_language_en_returns_200(self, django_user_model):
        """language=en is an accepted choice."""
        user = _make_user(django_user_model, "gpd_en")
        url = reverse(_URL_NAME)
        payload = {**_VALID_PAYLOAD, "language": "en"}
        with patch(
            "ai_assistant.views_b2b.get_llm_provider",
            return_value=_llm_mock("A great smartphone."),
        ):
            response = _authed_client(user).post(url, data=payload, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["description"] == "A great smartphone."


# ---------------------------------------------------------------------------
# Field-name contract — catches frontend/backend mismatches
# ---------------------------------------------------------------------------


class TestGenerateProductDescriptionFieldContract:
    """
    Verify that the API rejects payloads with wrong field names.

    This class is the regression guard for task #202: the frontend was sending
    `product_name` instead of `name`, and the backend silently accepted it
    (returning a 400 only when LLM was called with an empty name, or
    succeeding with an empty string, depending on the validation path).
    These tests ensure that:
      1. Correct field name `name` is accepted.
      2. Wrong field name `product_name` is rejected with 400.
    """

    def test_correct_field_name_accepted(self, django_user_model):
        user = _make_user(django_user_model, "gpd_contract_ok")
        url = reverse(_URL_NAME)
        with patch(
            "ai_assistant.views_b2b.get_llm_provider",
            return_value=_llm_mock(),
        ):
            response = _authed_client(user).post(
                url, data={"name": "Планшет ABC"}, format="json"
            )
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_wrong_field_name_product_name_returns_400(self, django_user_model):
        """
        Sending `product_name` (historical bug from task #202) must return 400.

        The `name` field is required; the misspelled key `product_name` is
        ignored by DRF, so `name` stays missing → validation error.
        """
        user = _make_user(django_user_model, "gpd_contract_bad")
        url = reverse(_URL_NAME)
        payload = {
            "product_name": "Смартфон XYZ Pro",
            "brand": "TechBrand",
        }
        response = _authed_client(user).post(url, data=payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "name" in response.data, (
            "Expected a validation error on the `name` field when `product_name` is sent instead"
        )
        error_messages = [str(e) for e in response.data["name"]]
        assert any("required" in msg.lower() or "обязател" in msg.lower() for msg in error_messages), (
            f"Expected a 'required' validation message on `name`, got: {error_messages}"
        )


# ---------------------------------------------------------------------------
# Invalid requests — 400 Bad Request
# ---------------------------------------------------------------------------


class TestGenerateProductDescriptionInvalidRequests:
    """Missing or incorrect values must return 400 with informative errors."""

    def test_missing_name_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "gpd_no_name")
        url = reverse(_URL_NAME)
        payload = {
            "brand": "TechBrand",
            "model": "XYZ-2024",
            "characteristics": "Какие-то характеристики",
        }
        response = _authed_client(user).post(url, data=payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "name" in response.data

    def test_invalid_language_choice_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "gpd_bad_lang")
        url = reverse(_URL_NAME)
        payload = {**_VALID_PAYLOAD, "language": "de"}
        response = _authed_client(user).post(url, data=payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "language" in response.data

    def test_name_exceeding_max_length_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "gpd_long_name")
        url = reverse(_URL_NAME)
        payload = {**_VALID_PAYLOAD, "name": "А" * 256}
        response = _authed_client(user).post(url, data=payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "name" in response.data

    def test_empty_body_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "gpd_empty")
        url = reverse(_URL_NAME)
        response = _authed_client(user).post(url, data={}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "name" in response.data
