"""
Tests for the `include_catalog_suggestions` flag on POST /api/v1/ai/shopping-advice/.

Verifies that:
- When include_catalog_suggestions=False (default), no catalog context is injected,
  even for users who have a Wishlist record (the previous implicit injection is gone).
- When include_catalog_suggestions=True and catalog has products, the AI prompt
  is enriched with supplier catalog data and catalog_suggestions_included=True in response.
- Catalog products are matched to wishlist item names (relevance filtering).
- No duplication: catalog appears at most once in the prompt.
- When include_catalog_suggestions=True and catalog is empty, catalog_suggestions_included=False.
- The new field is optional and defaults to False (backward-compatible).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.providers.base import LLMResponse
from network.models import NetworkNode, Product, UserProfile, Wishlist, WishlistItem

pytestmark = pytest.mark.django_db

_URL = "ai-shopping-advice"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _llm_mock(content: str = "Совет") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(
        content=content,
        tokens_input=5,
        tokens_output=10,
    )
    return provider


def _make_user(django_user_model, username: str):
    return django_user_model.objects.create_user(
        username=username, email=f"{username}@example.com", password="pw"
    )


def _auth_client(django_user_model, username: str = "testuser") -> tuple:
    user = _make_user(django_user_model, username)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, user


def _make_supplier_node(name: str = "Поставщик А") -> NetworkNode:
    return NetworkNode.objects.create(
        name=name,
        node_type="FACTORY",
        country="RU",
        city="Москва",
        email="supplier@example.com",
        street="Тестовая",
        house_number="1",
    )


def _make_product(node: NetworkNode, name: str = "Ноутбук", price: str = "50000", stock: int = 10) -> Product:
    return Product.objects.create(
        name=name,
        model=name,
        release_date=date(2024, 1, 1),
        network_node=node,
        price=Decimal(price),
        currency="RUB",
        stock=stock,
    )


def _add_wishlist_item(user, name: str, price: str = "10000") -> WishlistItem:
    wishlist, _ = Wishlist.objects.get_or_create(user=user)
    return WishlistItem.objects.create(
        wishlist=wishlist,
        name=name,
        price=Decimal(price),
        priority="MEDIUM",
        status="WANT",
    )


def _capture_messages() -> tuple[list, MagicMock]:
    """Returns (messages_list, provider_mock) that records all LLM calls."""
    captured: list = []
    provider = MagicMock()

    def _chat(messages, **kwargs):
        captured.extend(messages)
        return LLMResponse(content="ok", tokens_input=5, tokens_output=5)

    provider.chat.side_effect = _chat
    return captured, provider


# ---------------------------------------------------------------------------
# Tests: flag=False — catalog must NOT appear even with a real wishlist
# ---------------------------------------------------------------------------


class TestFlagFalseNoCatalogLeak:
    """Critical: flag=False must suppress catalog context for users with wishlist records."""

    def test_user_with_wishlist_flag_false_no_catalog_in_prompt(self, django_user_model):
        """User HAS a wishlist. Catalog in DB. flag=False → catalog must NOT appear in prompt."""
        node = _make_supplier_node("Скрытый поставщик XYZ")
        _make_product(node, "Товар Скрытый ABCDEF", "10000", stock=5)

        client, user = _auth_client(django_user_model, "leak_false_flag")
        _add_wishlist_item(user, "Товар Скрытый ABCDEF")

        captured, provider = _capture_messages()
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider):
            response = client.post(reverse(_URL), data={}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["catalog_suggestions_included"] is False
        full_prompt = " ".join(m.get("content", "") for m in captured)
        # Catalog block header must NOT appear
        assert "B2B-каталог" not in full_prompt
        assert "Скрытый поставщик XYZ" not in full_prompt

    def test_user_with_empty_wishlist_flag_false_no_catalog_in_prompt(self, django_user_model):
        """User has a Wishlist record but no WANT items. flag=False → no catalog."""
        node = _make_supplier_node("Невидимый поставщик")
        _make_product(node, "Невидимый товар XYZ", "5000", stock=3)

        client, user = _auth_client(django_user_model, "leak_empty_wl_false")
        Wishlist.objects.create(user=user)  # empty wishlist

        captured, provider = _capture_messages()
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider):
            response = client.post(reverse(_URL), data={}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["catalog_suggestions_included"] is False
        full_prompt = " ".join(m.get("content", "") for m in captured)
        assert "Невидимый товар XYZ" not in full_prompt


# ---------------------------------------------------------------------------
# Tests: flag=True — catalog injected exactly once
# ---------------------------------------------------------------------------


class TestFlagTrueCatalogInjected:
    """When flag=True and catalog has items, prompt is enriched exactly once."""

    def test_catalog_injected_once_no_duplication(self, django_user_model):
        """Catalog block header appears exactly once (no duplication) even with a wishlist."""
        node = _make_supplier_node("Поставщик Один раз")
        _make_product(node, "Уникальный товар ОДИН РАЗ", "20000", stock=5)

        client, user = _auth_client(django_user_model, "catflag_once")
        _add_wishlist_item(user, "Уникальный товар ОДИН РАЗ")

        captured, provider = _capture_messages()
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider):
            response = client.post(
                reverse(_URL), data={"include_catalog_suggestions": True}, format="json"
            )

        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["catalog_suggestions_included"] is True
        full_prompt = " ".join(m.get("content", "") for m in captured)
        # Catalog header should appear exactly once
        assert full_prompt.count("B2B-каталог") == 1

    def test_wishlist_item_name_matches_catalog_product(self, django_user_model):
        """When wishlist has 'Ноутбук', a catalog product 'Ноутбук ASUS' is matched."""
        node = _make_supplier_node("Поставщик Ноутбуков")
        _make_product(node, "Ноутбук ASUS", "55000", stock=3)
        _make_product(node, "Чайник Bosch", "5000", stock=10)  # unrelated

        client, user = _auth_client(django_user_model, "catflag_match")
        _add_wishlist_item(user, "Ноутбук HP")  # token "ноутбук" matches

        captured, provider = _capture_messages()
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider):
            response = client.post(
                reverse(_URL), data={"include_catalog_suggestions": True}, format="json"
            )

        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["catalog_suggestions_included"] is True
        full_prompt = " ".join(m.get("content", "") for m in captured)
        # Matched product appears
        assert "Ноутбук ASUS" in full_prompt

    def test_catalog_suggestions_included_true_in_response(self, django_user_model):
        """Response field catalog_suggestions_included=True when catalog has products."""
        node = _make_supplier_node("Поставщик В")
        _make_product(node, "Ноутбук Dell", "55000", stock=3)

        client, _ = _auth_client(django_user_model, "catflag_true")
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=_llm_mock("Купи Dell")):
            response = client.post(
                reverse(_URL),
                data={"include_catalog_suggestions": True},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["catalog_suggestions_included"] is True

    def test_catalog_context_injected_into_llm_prompt(self, django_user_model):
        """Supplier catalog product names appear in the LLM messages when flag is set."""
        node = _make_supplier_node("Поставщик Г")
        _make_product(node, "Монитор LG", "25000", stock=8)

        client, _ = _auth_client(django_user_model, "catflag_inject")
        captured, provider = _capture_messages()
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider):
            response = client.post(
                reverse(_URL),
                data={"include_catalog_suggestions": True},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        full_prompt = " ".join(m.get("content", "") for m in captured)
        assert "Монитор LG" in full_prompt

    def test_supplier_name_appears_in_prompt(self, django_user_model):
        """Supplier node name is part of the catalog context in the prompt."""
        node = _make_supplier_node("ГлавПоставщик")
        _make_product(node, "Клавиатура Logitech", "5000", stock=20)

        client, _ = _auth_client(django_user_model, "catflag_supplier_name")
        captured, provider = _capture_messages()
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider):
            response = client.post(
                reverse(_URL),
                data={"include_catalog_suggestions": True},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        full_prompt = " ".join(m.get("content", "") for m in captured)
        assert "ГлавПоставщик" in full_prompt

    def test_out_of_stock_products_excluded_from_catalog(self, django_user_model):
        """Products with stock=0 are not included in the catalog context."""
        node = _make_supplier_node("Поставщик Д")
        _make_product(node, "Товар в наличии", "10000", stock=5)
        _make_product(node, "Товар отсутствует", "20000", stock=0)

        client, _ = _auth_client(django_user_model, "catflag_no_stock")
        captured, provider = _capture_messages()
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider):
            response = client.post(
                reverse(_URL),
                data={"include_catalog_suggestions": True},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        full_prompt = " ".join(m.get("content", "") for m in captured)
        assert "Товар в наличии" in full_prompt
        assert "Товар отсутствует" not in full_prompt

    def test_response_contains_standard_fields(self, django_user_model):
        """Response includes all standard fields alongside new catalog flag."""
        node = _make_supplier_node("Поставщик Е")
        _make_product(node, "Принтер Canon", "12000", stock=2)

        client, _ = _auth_client(django_user_model, "catflag_fields")
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=_llm_mock("Совет")):
            response = client.post(
                reverse(_URL),
                data={"include_catalog_suggestions": True},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        for field in ("advice", "wishlist_summary", "provider", "latency_ms", "catalog_suggestions_included"):
            assert field in response.data, f"Missing field: {field}"


# ---------------------------------------------------------------------------
# Tests: include_catalog_suggestions=True with empty catalog
# ---------------------------------------------------------------------------


class TestShoppingAdviceWithEmptyCatalog:
    """When flag is True but no products have stock > 0, flag is False in response."""

    def test_empty_catalog_returns_false_flag(self, django_user_model):
        """No products with stock > 0 → catalog_suggestions_included=False."""
        node = _make_supplier_node("Пустой склад")
        _make_product(node, "Нет в наличии", "999", stock=0)

        client, _ = _auth_client(django_user_model, "catflag_empty")
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=_llm_mock()):
            response = client.post(
                reverse(_URL),
                data={"include_catalog_suggestions": True},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["catalog_suggestions_included"] is False

    def test_no_products_at_all_returns_false_flag(self, django_user_model):
        """Empty database → catalog_suggestions_included=False."""
        client, _ = _auth_client(django_user_model, "catflag_noproducts")
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=_llm_mock()):
            response = client.post(
                reverse(_URL),
                data={"include_catalog_suggestions": True},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["catalog_suggestions_included"] is False


# ---------------------------------------------------------------------------
# Tests: backward compatibility
# ---------------------------------------------------------------------------


class TestShoppingAdviceBackwardCompat:
    """Existing callers without include_catalog_suggestions should be unaffected."""

    def test_empty_payload_still_returns_200(self, django_user_model):
        client, _ = _auth_client(django_user_model, "compat_empty")
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=_llm_mock()):
            response = client.post(reverse(_URL), data={}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert "catalog_suggestions_included" in response.data

    def test_budget_only_payload_still_returns_200(self, django_user_model):
        client, _ = _auth_client(django_user_model, "compat_budget")
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=_llm_mock()):
            response = client.post(reverse(_URL), data={"budget": "5000"}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["catalog_suggestions_included"] is False

    def test_unauthenticated_returns_401(self):
        response = APIClient().post(reverse(_URL), data={"include_catalog_suggestions": True}, format="json")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_b2b_user_can_use_flag(self, django_user_model):
        """B2B user can use include_catalog_suggestions without 403."""
        user = _make_user(django_user_model, "b2b_catflag")
        profile = user.profile
        profile.account_type = UserProfile.AccountType.B2B
        profile.save()

        client = APIClient()
        client.force_authenticate(user=user)

        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=_llm_mock("B2B совет")):
            response = client.post(
                reverse(_URL),
                data={"include_catalog_suggestions": True},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert "catalog_suggestions_included" in response.data
