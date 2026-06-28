"""
Tests for the multi-strategy product parsing introduced in task #190.

Covers:
- _extract_json_ld_product: JSON-LD extraction from raw HTML
- _WB_URL_RE / _OZON_URL_RE: URL pattern matching
- _fetch_wb_product: Wildberries card API (mocked)
- ParseProductUrlView strategy priority:
    1. Wildberries card API  → confidence "high" without LLM call
    2. JSON-LD in HTML       → confidence "high" without LLM call
    3. og meta + LLM         → confidence "high"/"low"
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.views_shopping import (
    _OZON_URL_RE,
    _WB_URL_RE,
    _extract_json_ld_product,
)

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _make_user(django_user_model, username: str):
    user = django_user_model.objects.create_user(username=username, password="pw")
    return user


def _authed_client(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


# ---------------------------------------------------------------------------
# _extract_json_ld_product unit tests
# ---------------------------------------------------------------------------


class TestExtractJsonLdProduct:
    """Unit tests for JSON-LD extraction helper (no HTTP)."""

    def test_returns_empty_when_no_script(self):
        html = "<html><body><h1>Product</h1></body></html>"
        result = _extract_json_ld_product(html)
        assert result == {"name": "", "price": "", "description": ""}

    def test_returns_empty_for_non_product_type(self):
        html = """
        <script type="application/ld+json">
        {"@type": "Organization", "name": "Acme Corp"}
        </script>
        """
        result = _extract_json_ld_product(html)
        assert result["name"] == ""

    def test_extracts_product_name(self):
        html = """
        <script type="application/ld+json">
        {"@type": "Product", "name": "Samsung Galaxy S24"}
        </script>
        """
        result = _extract_json_ld_product(html)
        assert result["name"] == "Samsung Galaxy S24"

    def test_extracts_price_from_offers_dict(self):
        html = """
        <script type="application/ld+json">
        {
          "@type": "Product",
          "name": "Widget Pro",
          "offers": {"@type": "Offer", "price": "4990", "priceCurrency": "RUB"}
        }
        </script>
        """
        result = _extract_json_ld_product(html)
        assert result["name"] == "Widget Pro"
        assert result["price"] == "4990"

    def test_extracts_price_from_offers_list(self):
        html = """
        <script type="application/ld+json">
        {
          "@type": "Product",
          "name": "Gadget X",
          "offers": [{"price": "1999"}, {"price": "2499"}]
        }
        </script>
        """
        result = _extract_json_ld_product(html)
        assert result["price"] == "1999"

    def test_extracts_description(self):
        html = """
        <script type="application/ld+json">
        {"@type": "Product", "name": "N", "description": "Great item for home use"}
        </script>
        """
        result = _extract_json_ld_product(html)
        assert result["description"] == "Great item for home use"

    def test_description_truncated_to_500_chars(self):
        long_desc = "x" * 600
        html = f"""
        <script type="application/ld+json">
        {{"@type": "Product", "name": "N", "description": "{long_desc}"}}
        </script>
        """
        result = _extract_json_ld_product(html)
        assert len(result["description"]) == 500

    def test_ignores_invalid_json_block(self):
        html = """
        <script type="application/ld+json">
        NOT VALID JSON {{{
        </script>
        <script type="application/ld+json">
        {"@type": "Product", "name": "Valid Product"}
        </script>
        """
        result = _extract_json_ld_product(html)
        assert result["name"] == "Valid Product"

    def test_extracts_first_product_from_list(self):
        html = """
        <script type="application/ld+json">
        [
          {"@type": "BreadcrumbList"},
          {"@type": "Product", "name": "First Product"}
        ]
        </script>
        """
        result = _extract_json_ld_product(html)
        assert result["name"] == "First Product"

    def test_price_missing_when_no_offers(self):
        html = """
        <script type="application/ld+json">
        {"@type": "Product", "name": "No Price Item"}
        </script>
        """
        result = _extract_json_ld_product(html)
        assert result["price"] == ""


# ---------------------------------------------------------------------------
# URL regex pattern tests
# ---------------------------------------------------------------------------


class TestMarketplaceUrlPatterns:
    """Unit tests for WB and Ozon URL regex patterns."""

    def test_wb_standard_url(self):
        url = "https://www.wildberries.ru/catalog/12345678/detail.aspx"
        m = _WB_URL_RE.search(url)
        assert m is not None
        assert m.group(1) == "12345678"

    def test_wb_short_domain(self):
        url = "https://wb.ru/catalog/99001122/detail.aspx"
        m = _WB_URL_RE.search(url)
        assert m is not None
        assert m.group(1) == "99001122"

    def test_wb_no_match_for_ozon(self):
        url = "https://www.ozon.ru/product/some-product-123456/"
        assert _WB_URL_RE.search(url) is None

    def test_ozon_standard_url(self):
        url = "https://www.ozon.ru/product/smartfon-apple-iphone-16-pro-256gb-123456789/"
        m = _OZON_URL_RE.search(url)
        assert m is not None
        assert m.group(1) == "123456789"

    def test_ozon_t_url(self):
        url = "https://www.ozon.ru/t/some-promo-page-987654/"
        m = _OZON_URL_RE.search(url)
        assert m is not None

    def test_ozon_no_match_for_wb(self):
        url = "https://www.wildberries.ru/catalog/12345/detail.aspx"
        assert _OZON_URL_RE.search(url) is None

    def test_generic_url_no_match(self):
        url = "https://www.example.com/shop/product/42"
        assert _WB_URL_RE.search(url) is None
        assert _OZON_URL_RE.search(url) is None


# ---------------------------------------------------------------------------
# ParseProductUrlView — strategy priority integration tests
# ---------------------------------------------------------------------------

_WB_URL = "https://www.wildberries.ru/catalog/12345678/detail.aspx"
_OZON_URL = "https://www.ozon.ru/product/smartfon-iphone-16-pro-987654321/"
_GENERIC_URL = "https://www.example-shop.com/product/widget"


class TestParseProductUrlStrategyWB:
    """Strategy 1: Wildberries card API takes priority over scraping."""

    def test_wb_url_uses_api_result_without_scraping(self, django_user_model):
        user = _make_user(django_user_model, "wb_test_1")
        client = _authed_client(user)

        wb_api_result = {"name": "Samsung Galaxy S24 Ultra", "price": "89999", "description": ""}
        with (
            patch(
                "ai_assistant.views_shopping._fetch_wb_product",
                return_value=wb_api_result,
            ) as mock_wb,
            patch(
                "ai_assistant.views_shopping._scrape_meta",
            ) as mock_scrape,
            patch(
                "ai_assistant.views_shopping._parse_product_with_llm",
            ) as mock_llm,
        ):
            resp = client.post(
                reverse("ai-parse-product-url"),
                data={"url": _WB_URL},
                format="json",
            )

        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["name"] == "Samsung Galaxy S24 Ultra"
        assert resp.data["price"] == "89999"
        assert resp.data["confidence"] == "high"
        mock_wb.assert_called_once_with("12345678")
        mock_scrape.assert_not_called()
        mock_llm.assert_not_called()

    def test_wb_api_fallback_to_html_when_empty_result(self, django_user_model):
        user = _make_user(django_user_model, "wb_test_2")
        client = _authed_client(user)

        scraped_meta = {
            "og_title": "Fallback Product",
            "og_price": "",
            "og_description": "",
            "title": "Fallback Product",
            "json_ld": {"name": "", "price": "", "description": ""},
        }
        llm_result = {"name": "Fallback Product", "price": "5000", "notes": ""}

        with (
            patch("ai_assistant.views_shopping._fetch_wb_product", return_value={}),
            patch("ai_assistant.views_shopping._scrape_meta", return_value=scraped_meta),
            patch("ai_assistant.views_shopping._parse_product_with_llm", return_value=llm_result) as mock_llm,
        ):
            resp = client.post(
                reverse("ai-parse-product-url"),
                data={"url": _WB_URL},
                format="json",
            )

        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["name"] == "Fallback Product"
        assert resp.data["confidence"] == "high"
        mock_llm.assert_called_once()

    def test_wb_product_id_extracted_correctly(self, django_user_model):
        user = _make_user(django_user_model, "wb_test_3")
        client = _authed_client(user)

        with (
            patch("ai_assistant.views_shopping._fetch_wb_product", return_value={}) as mock_wb,
            patch(
                "ai_assistant.views_shopping._scrape_meta",
                return_value={
                    "og_title": "",
                    "og_price": "",
                    "og_description": "",
                    "title": "",
                    "json_ld": {"name": "", "price": "", "description": ""},
                },
            ),
            patch(
                "ai_assistant.views_shopping._parse_product_with_llm",
                return_value={"name": "", "price": "", "notes": ""},
            ),
        ):
            client.post(
                reverse("ai-parse-product-url"),
                data={"url": "https://www.wildberries.ru/catalog/99887766/detail.aspx"},
                format="json",
            )

        mock_wb.assert_called_once_with("99887766")


class TestParseProductUrlStrategyJsonLd:
    """Strategy 2: JSON-LD in HTML gives high confidence without LLM call."""

    def test_json_ld_used_when_og_tags_empty(self, django_user_model):
        user = _make_user(django_user_model, "jsonld_test_1")
        client = _authed_client(user)

        scraped_meta = {
            "og_title": "",
            "og_price": "",
            "og_description": "",
            "title": "Ozon — Покупайте",
            "json_ld": {
                "name": "Apple iPhone 16 Pro 256GB",
                "price": "129990",
                "description": "Смартфон Apple iPhone 16 Pro",
            },
        }

        with (
            patch("ai_assistant.views_shopping._fetch_wb_product", return_value={}),
            patch("ai_assistant.views_shopping._scrape_meta", return_value=scraped_meta),
            patch("ai_assistant.views_shopping._parse_product_with_llm") as mock_llm,
        ):
            resp = client.post(
                reverse("ai-parse-product-url"),
                data={"url": _OZON_URL},
                format="json",
            )

        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["name"] == "Apple iPhone 16 Pro 256GB"
        assert resp.data["price"] == "129990"
        assert resp.data["notes"] == "Смартфон Apple iPhone 16 Pro"
        assert resp.data["confidence"] == "high"
        mock_llm.assert_not_called()

    def test_json_ld_preferred_over_llm_for_generic_site(self, django_user_model):
        user = _make_user(django_user_model, "jsonld_test_2")
        client = _authed_client(user)

        scraped_meta = {
            "og_title": "Some Generic Title — Shop",
            "og_price": "",
            "og_description": "",
            "title": "Some Generic Title",
            "json_ld": {
                "name": "Widget Pro Max",
                "price": "2999",
                "description": "",
            },
        }

        with (
            patch("ai_assistant.views_shopping._scrape_meta", return_value=scraped_meta),
            patch("ai_assistant.views_shopping._parse_product_with_llm") as mock_llm,
        ):
            resp = client.post(
                reverse("ai-parse-product-url"),
                data={"url": _GENERIC_URL},
                format="json",
            )

        assert resp.data["name"] == "Widget Pro Max"
        assert resp.data["confidence"] == "high"
        mock_llm.assert_not_called()

    def test_json_ld_empty_falls_through_to_llm(self, django_user_model):
        user = _make_user(django_user_model, "jsonld_test_3")
        client = _authed_client(user)

        scraped_meta = {
            "og_title": "Product Page",
            "og_price": "999",
            "og_description": "",
            "title": "Product Page",
            "json_ld": {"name": "", "price": "", "description": ""},
        }
        llm_result = {"name": "Product Name From LLM", "price": "999", "notes": ""}

        with (
            patch("ai_assistant.views_shopping._scrape_meta", return_value=scraped_meta),
            patch("ai_assistant.views_shopping._parse_product_with_llm", return_value=llm_result) as mock_llm,
        ):
            resp = client.post(
                reverse("ai-parse-product-url"),
                data={"url": _GENERIC_URL},
                format="json",
            )

        assert resp.data["name"] == "Product Name From LLM"
        mock_llm.assert_called_once()


class TestParseProductUrlStrategyLLM:
    """Strategy 3: og meta + LLM fallback."""

    def test_llm_strategy_returns_high_confidence_when_name_found(self, django_user_model):
        user = _make_user(django_user_model, "llm_test_1")
        client = _authed_client(user)

        scraped_meta = {
            "og_title": "LEGO Technic Bugatti",
            "og_price": "14990",
            "og_description": "Конструктор LEGO",
            "title": "LEGO Technic Bugatti",
            "json_ld": {"name": "", "price": "", "description": ""},
        }
        llm_result = {"name": "LEGO Technic Bugatti Chiron", "price": "14990", "notes": "Конструктор LEGO"}

        with (
            patch("ai_assistant.views_shopping._scrape_meta", return_value=scraped_meta),
            patch("ai_assistant.views_shopping._parse_product_with_llm", return_value=llm_result),
        ):
            resp = client.post(
                reverse("ai-parse-product-url"),
                data={"url": _GENERIC_URL},
                format="json",
            )

        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["confidence"] == "high"
        assert resp.data["name"] == "LEGO Technic Bugatti Chiron"

    def test_confidence_low_when_all_strategies_fail(self, django_user_model):
        user = _make_user(django_user_model, "llm_test_2")
        client = _authed_client(user)

        empty_meta = {
            "og_title": "",
            "og_price": "",
            "og_description": "",
            "title": "",
            "json_ld": {"name": "", "price": "", "description": ""},
        }

        with (
            patch("ai_assistant.views_shopping._scrape_meta", return_value=empty_meta),
            patch(
                "ai_assistant.views_shopping._parse_product_with_llm",
                return_value={"name": "", "price": "", "notes": ""},
            ),
        ):
            resp = client.post(
                reverse("ai-parse-product-url"),
                data={"url": _GENERIC_URL},
                format="json",
            )

        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["confidence"] == "low"
        assert resp.data["name"] == ""

    def test_llm_exception_returns_low_confidence(self, django_user_model):
        user = _make_user(django_user_model, "llm_test_3")
        client = _authed_client(user)

        empty_meta = {
            "og_title": "",
            "og_price": "",
            "og_description": "",
            "title": "",
            "json_ld": {"name": "", "price": "", "description": ""},
        }

        with (
            patch("ai_assistant.views_shopping._scrape_meta", return_value=empty_meta),
            patch(
                "ai_assistant.views_shopping._parse_product_with_llm",
                side_effect=RuntimeError("LLM unavailable"),
            ),
        ):
            resp = client.post(
                reverse("ai-parse-product-url"),
                data={"url": _GENERIC_URL},
                format="json",
            )

        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["confidence"] == "low"
