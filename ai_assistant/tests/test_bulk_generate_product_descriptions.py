"""
Tests for POST /api/v1/ai/bulk-generate-product-descriptions/

Covers: auth guard, valid requests, response shape (total/succeeded/failed),
missing product IDs, out-of-catalog products (stock=0), serializer validation,
and LLM failure handling.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.providers.base import LLMResponse
from network.models import Category, NetworkNode, Product

pytestmark = pytest.mark.django_db

_URL_NAME = "ai-bulk-generate-product-descriptions"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _llm_mock(content: str = "Описание товара.") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(
        content=content,
        tokens_input=10,
        tokens_output=20,
    )
    return provider


def _make_user(django_user_model, username: str):
    return django_user_model.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="pw",
    )


def _authed_client(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


_node_counter = 0


def _make_node() -> NetworkNode:
    global _node_counter
    _node_counter += 1
    return NetworkNode.objects.create(
        name=f"TestNode{_node_counter}",
        node_type="FACTORY",
        hierarchy_level=0,
        email=f"node{_node_counter}@example.com",
        city="Москва",
        country="Россия",
        street="Тестовая",
        house_number="1",
    )


def _make_product(node: NetworkNode, *, name: str = "Тестовый товар", stock: int = 10) -> Product:
    cat, _ = Category.objects.get_or_create(name="Электроника", slug="electronics")
    import datetime
    return Product.objects.create(
        name=name,
        model="MODEL-X",
        brand="Brand",
        price="999.00",
        currency="RUB",
        stock=stock,
        network_node=node,
        category=cat,
        release_date=datetime.date(2024, 1, 1),
    )


# ---------------------------------------------------------------------------
# Authentication guard
# ---------------------------------------------------------------------------


class TestBulkGenerateAuth:
    def test_unauthenticated_returns_401(self):
        url = reverse(_URL_NAME)
        response = APIClient().post(url, data={"product_ids": [1]}, format="json")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


# ---------------------------------------------------------------------------
# Serializer validation
# ---------------------------------------------------------------------------


class TestBulkGenerateValidation:
    def test_empty_product_ids_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "bulk_val_empty")
        url = reverse(_URL_NAME)
        response = _authed_client(user).post(url, data={"product_ids": []}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_missing_product_ids_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "bulk_val_missing")
        url = reverse(_URL_NAME)
        response = _authed_client(user).post(url, data={}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "product_ids" in response.data

    def test_too_many_product_ids_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "bulk_val_many")
        url = reverse(_URL_NAME)
        response = _authed_client(user).post(
            url, data={"product_ids": list(range(1, 102))}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_invalid_language_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "bulk_val_lang")
        url = reverse(_URL_NAME)
        response = _authed_client(user).post(
            url, data={"product_ids": [1], "language": "de"}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST


# ---------------------------------------------------------------------------
# Valid requests — response shape
# ---------------------------------------------------------------------------


class TestBulkGenerateResponseShape:
    def test_single_valid_product_returns_200(self, django_user_model):
        user = _make_user(django_user_model, "bulk_shape_single")
        node = _make_node()
        product = _make_product(node, name="Ноутбук Pro", stock=5)
        url = reverse(_URL_NAME)

        with patch("ai_assistant.views_b2b.get_llm_provider", return_value=_llm_mock("Отличный ноутбук.")):
            response = _authed_client(user).post(
                url, data={"product_ids": [product.id]}, format="json"
            )

        assert response.status_code == status.HTTP_200_OK, response.data
        data = response.data
        assert data["total"] == 1
        assert data["succeeded"] == 1
        assert data["failed"] == 0
        assert "provider" in data
        assert len(data["results"]) == 1
        result = data["results"][0]
        assert result["product_id"] == product.id
        assert result["description"] == "Отличный ноутбук."
        assert result["error"] is None

    def test_multiple_valid_products_all_succeed(self, django_user_model):
        user = _make_user(django_user_model, "bulk_shape_multi")
        node = _make_node()
        p1 = _make_product(node, name="Товар А", stock=3)
        p2 = _make_product(node, name="Товар Б", stock=7)
        url = reverse(_URL_NAME)

        with patch("ai_assistant.views_b2b.get_llm_provider", return_value=_llm_mock("Описание.")):
            response = _authed_client(user).post(
                url, data={"product_ids": [p1.id, p2.id]}, format="json"
            )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["total"] == 2
        assert response.data["succeeded"] == 2
        assert response.data["failed"] == 0
        result_ids = {r["product_id"] for r in response.data["results"]}
        assert result_ids == {p1.id, p2.id}

    def test_unknown_product_id_counted_as_failed(self, django_user_model):
        user = _make_user(django_user_model, "bulk_shape_unknown")
        url = reverse(_URL_NAME)
        nonexistent_id = 999999

        with patch("ai_assistant.views_b2b.get_llm_provider", return_value=_llm_mock()):
            response = _authed_client(user).post(
                url, data={"product_ids": [nonexistent_id]}, format="json"
            )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["total"] == 1
        assert response.data["succeeded"] == 0
        assert response.data["failed"] == 1
        result = response.data["results"][0]
        assert result["product_id"] == nonexistent_id
        assert result["error"] is not None
        assert result["description"] == ""

    def test_mixed_valid_and_unknown_ids(self, django_user_model):
        user = _make_user(django_user_model, "bulk_shape_mixed")
        node = _make_node()
        product = _make_product(node, name="Реальный товар", stock=2)
        nonexistent_id = 888888
        url = reverse(_URL_NAME)

        with patch("ai_assistant.views_b2b.get_llm_provider", return_value=_llm_mock("Описание.")):
            response = _authed_client(user).post(
                url, data={"product_ids": [product.id, nonexistent_id]}, format="json"
            )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["total"] == 2
        assert response.data["succeeded"] == 1
        assert response.data["failed"] == 1


# ---------------------------------------------------------------------------
# Catalog visibility scoping (stock > 0)
# ---------------------------------------------------------------------------


class TestBulkGenerateCatalogScope:
    def test_out_of_stock_product_is_not_found(self, django_user_model):
        """Products with stock=0 are not in the supplier catalog and should return an error."""
        user = _make_user(django_user_model, "bulk_scope_zero_stock")
        node = _make_node()
        product = _make_product(node, name="Нет в наличии", stock=0)
        url = reverse(_URL_NAME)

        with patch("ai_assistant.views_b2b.get_llm_provider", return_value=_llm_mock()):
            response = _authed_client(user).post(
                url, data={"product_ids": [product.id]}, format="json"
            )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["succeeded"] == 0
        assert response.data["failed"] == 1
        assert response.data["results"][0]["error"] is not None


# ---------------------------------------------------------------------------
# LLM failure handling
# ---------------------------------------------------------------------------


class TestBulkGenerateLLMFailure:
    def test_llm_error_for_one_product_does_not_abort_batch(self, django_user_model):
        """If LLM chat fails for one product, the others should still succeed."""
        user = _make_user(django_user_model, "bulk_llm_partial")
        node = _make_node()
        p1 = _make_product(node, name="Товар OK", stock=5)
        p2 = _make_product(node, name="Товар Error", stock=3)
        url = reverse(_URL_NAME)

        good_response = LLMResponse(content="Успешное описание.", tokens_input=5, tokens_output=10)
        chat_call_count = 0

        def _chat_side_effect(messages):
            nonlocal chat_call_count
            chat_call_count += 1
            if chat_call_count == 1:
                return good_response
            raise RuntimeError("LLM unavailable")

        provider_mock = MagicMock()
        provider_mock.chat.side_effect = _chat_side_effect

        with patch("ai_assistant.views_b2b.get_llm_provider", return_value=provider_mock):
            response = _authed_client(user).post(
                url, data={"product_ids": [p1.id, p2.id]}, format="json"
            )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["total"] == 2
        assert response.data["succeeded"] == 1
        assert response.data["failed"] == 1

    def test_provider_init_failure_returns_503(self, django_user_model):
        """If the LLM provider itself cannot be initialised, return 503."""
        user = _make_user(django_user_model, "bulk_llm_503")
        url = reverse(_URL_NAME)

        with patch(
            "ai_assistant.views_b2b.get_llm_provider",
            side_effect=RuntimeError("Provider not configured"),
        ):
            response = _authed_client(user).post(
                url, data={"product_ids": [1]}, format="json"
            )

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
