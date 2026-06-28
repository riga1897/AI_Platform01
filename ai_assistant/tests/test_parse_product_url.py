"""Tests for the ParseProductUrlView (POST /api/v1/ai/parse-product-url/)."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

_URL = "/api/v1/ai/parse-product-url/"
_PRODUCT_URL = "https://example.com/product/123"

_FAKE_META = {
    "og_title": "Super Widget Pro",
    "og_price": "4999",
    "og_description": "A very fine widget for all occasions",
    "title": "Super Widget Pro — Best Store",
}

_FAKE_PARSED = {
    "name": "Super Widget Pro",
    "price": "4999",
    "notes": "A very fine widget",
}


def _make_user(django_user_model, username="parseuser"):
    return django_user_model.objects.create_user(
        username=username, email=f"{username}@example.com", password="pw"
    )


def _client(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


class TestParseProductUrlSuccess:
    """Valid URL + successful scrape + successful LLM → 200 with structured data."""

    def test_returns_200_with_name_price_notes_high_confidence(self, django_user_model):
        user = _make_user(django_user_model, "parse_ok")
        with patch(
            "ai_assistant.views_shopping._scrape_meta",
            return_value=_FAKE_META,
        ), patch(
            "ai_assistant.views_shopping._parse_product_with_llm",
            return_value=_FAKE_PARSED,
        ):
            response = _client(user).post(_URL, data={"url": _PRODUCT_URL}, format="json")

        assert response.status_code == status.HTTP_200_OK
        data = response.data
        assert data["name"] == "Super Widget Pro"
        assert data["price"] == "4999"
        assert data["notes"] == "A very fine widget"
        assert data["url"] == _PRODUCT_URL
        assert data["confidence"] == "high"

    def test_ai_interaction_logged(self, django_user_model):
        from ai_assistant.models import AIInteraction

        user = _make_user(django_user_model, "parse_log")
        with patch(
            "ai_assistant.views_shopping._scrape_meta",
            return_value=_FAKE_META,
        ), patch(
            "ai_assistant.views_shopping._parse_product_with_llm",
            return_value=_FAKE_PARSED,
        ):
            _client(user).post(_URL, data={"url": _PRODUCT_URL}, format="json")

        assert AIInteraction.objects.filter(session_id="parse-product-url", user=user).exists()


class TestParseProductUrlScrapeFailure:
    """Network/scraping errors → 200 with empty fields and confidence=low."""

    def test_network_error_returns_low_confidence(self, django_user_model):
        user = _make_user(django_user_model, "parse_scrape_err")
        with patch(
            "ai_assistant.views_shopping._scrape_meta",
            side_effect=ConnectionError("network is down"),
        ):
            response = _client(user).post(_URL, data={"url": _PRODUCT_URL}, format="json")

        assert response.status_code == status.HTTP_200_OK
        data = response.data
        assert data["name"] == ""
        assert data["price"] == ""
        assert data["notes"] == ""
        assert data["url"] == _PRODUCT_URL
        assert data["confidence"] == "low"

    def test_ssrf_blocked_url_returns_400(self, django_user_model):
        from ai_assistant.views_shopping import SSRFBlockedError

        user = _make_user(django_user_model, "parse_ssrf")
        with patch(
            "ai_assistant.views_shopping._scrape_meta",
            side_effect=SSRFBlockedError("loopback address"),
        ):
            response = _client(user).post(_URL, data={"url": _PRODUCT_URL}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "недоступен" in response.data.get("detail", "").lower()

    def test_http_error_returns_low_confidence(self, django_user_model):
        import httpx

        user = _make_user(django_user_model, "parse_http_err")
        with patch(
            "ai_assistant.views_shopping._scrape_meta",
            side_effect=httpx.HTTPStatusError(
                "404",
                request=None,  # type: ignore[arg-type]
                response=None,  # type: ignore[arg-type]
            ),
        ):
            response = _client(user).post(_URL, data={"url": _PRODUCT_URL}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert response.data["confidence"] == "low"


class TestParseProductUrlLLMFailure:
    """LLM JSON parse failure → 200 with empty fields and confidence=low."""

    def test_json_decode_error_returns_low_confidence(self, django_user_model):
        user = _make_user(django_user_model, "parse_llm_json")
        with patch(
            "ai_assistant.views_shopping._scrape_meta",
            return_value=_FAKE_META,
        ), patch(
            "ai_assistant.views_shopping._parse_product_with_llm",
            side_effect=json.JSONDecodeError("Expecting value", "", 0),
        ):
            response = _client(user).post(_URL, data={"url": _PRODUCT_URL}, format="json")

        assert response.status_code == status.HTTP_200_OK
        data = response.data
        assert data["name"] == ""
        assert data["price"] == ""
        assert data["notes"] == ""
        assert data["url"] == _PRODUCT_URL
        assert data["confidence"] == "low"

    def test_llm_exception_returns_low_confidence(self, django_user_model):
        user = _make_user(django_user_model, "parse_llm_exc")
        with patch(
            "ai_assistant.views_shopping._scrape_meta",
            return_value=_FAKE_META,
        ), patch(
            "ai_assistant.views_shopping._parse_product_with_llm",
            side_effect=RuntimeError("LLM provider unreachable"),
        ):
            response = _client(user).post(_URL, data={"url": _PRODUCT_URL}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert response.data["confidence"] == "low"

    def test_empty_name_from_llm_gives_low_confidence(self, django_user_model):
        """LLM returns valid JSON but name is empty → confidence must be low."""
        user = _make_user(django_user_model, "parse_noname")
        with patch(
            "ai_assistant.views_shopping._scrape_meta",
            return_value=_FAKE_META,
        ), patch(
            "ai_assistant.views_shopping._parse_product_with_llm",
            return_value={"name": "", "price": "999", "notes": ""},
        ):
            response = _client(user).post(_URL, data={"url": _PRODUCT_URL}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert response.data["confidence"] == "low"
        assert response.data["price"] == "999"


class TestParseProductUrlInvalidInput:
    """Non-URL or missing input → 400."""

    def test_plain_string_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "parse_invalid")
        response = _client(user).post(_URL, data={"url": "not-a-url"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_missing_url_field_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "parse_missing")
        response = _client(user).post(_URL, data={}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_empty_string_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "parse_empty")
        response = _client(user).post(_URL, data={"url": ""}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_unauthenticated_returns_401(self):
        response = APIClient().post(_URL, data={"url": _PRODUCT_URL}, format="json")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
