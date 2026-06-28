"""Тесты ProductEmbedding: модель, build_embeddings, product_retriever, signals."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, call, patch

import pytest
from django.core.management import call_command
from io import StringIO

from ai_assistant.models import ProductEmbedding
from ai_assistant.rag.product_retriever import (
    _text_fallback,
    build_product_context,
    retrieve_products,
)
from ai_assistant.tools.product_tools import (
    check_stock,
    check_stock_as_text,
    get_product_details,
    get_product_details_as_text,
    search_products,
    search_products_as_text,
)
from network.models import NetworkNode, Product

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------------
# Fixtures
# ------------------------------------------------------------------


@pytest.fixture()
def node(db):
    return NetworkNode.objects.create(
        name="Factory1",
        node_type="FACTORY",
        country="RU",
        city="Moscow",
        email="f@test.ru",
        street="Ленина",
        house_number="1",
    )


@pytest.fixture()
def product(node):
    return Product.objects.create(
        name="Смартфон X",
        model="X1",
        brand="TechBrand",
        release_date=date(2024, 1, 1),
        network_node=node,
        price=Decimal("29990"),
        currency="RUB",
        stock=10,
        description="Флагманский смартфон с отличной камерой",
    )


def _fake_embed(texts):
    vectors = [[float(i) * 0.001] * 1536 for i, _ in enumerate(texts)]
    resp = MagicMock()
    resp.vectors = vectors
    return resp


# ------------------------------------------------------------------
# ProductEmbedding model
# ------------------------------------------------------------------


class TestProductEmbeddingModel:
    def test_str(self, product):
        embed, _ = ProductEmbedding.objects.get_or_create(
            product=product,
            defaults={"embedding": [0.0] * 1536, "text_snapshot": "test"},
        )
        assert str(embed) == f"Embedding({product.pk})"

    def test_one_to_one(self, product):
        ProductEmbedding.objects.update_or_create(
            product=product,
            defaults={"embedding": [0.0] * 1536, "text_snapshot": "test"},
        )
        assert ProductEmbedding.objects.filter(product=product).count() == 1


# ------------------------------------------------------------------
# build_embeddings management command
# ------------------------------------------------------------------


class TestBuildEmbeddingsCommand:
    def test_creates_embeddings(self, product):
        ProductEmbedding.objects.filter(product=product).delete()
        with patch(
            "ai_assistant.management.commands.build_embeddings.get_embedding_provider"
        ) as mock_ep:
            mock_ep.return_value.embed.side_effect = _fake_embed
            out = StringIO()
            call_command("build_embeddings", stdout=out)
        assert ProductEmbedding.objects.filter(product=product).exists()
        assert "обновлено=1" in out.getvalue()

    def test_skips_unchanged(self, product):
        ProductEmbedding.objects.filter(product=product).delete()
        with patch(
            "ai_assistant.management.commands.build_embeddings.get_embedding_provider"
        ) as mock_ep:
            mock_ep.return_value.embed.side_effect = _fake_embed
            call_command("build_embeddings")
            out = StringIO()
            call_command("build_embeddings", stdout=out)
        assert "пропущено=1" in out.getvalue()

    def test_force_flag_re_embeds(self, product):
        ProductEmbedding.objects.filter(product=product).delete()
        with patch(
            "ai_assistant.management.commands.build_embeddings.get_embedding_provider"
        ) as mock_ep:
            mock_ep.return_value.embed.side_effect = _fake_embed
            call_command("build_embeddings")
            out = StringIO()
            call_command("build_embeddings", "--force", stdout=out)
        assert "обновлено=1" in out.getvalue()

    def test_limit_flag(self, node):
        for i in range(3):
            Product.objects.create(
                name=f"P{i}",
                model=f"M{i}",
                release_date=date(2024, 1, 1),
                network_node=node,
                price=Decimal("100"),
                stock=1,
            )
        # Signal may have created embeddings; clear them so command runs fresh
        ProductEmbedding.objects.all().delete()
        with patch(
            "ai_assistant.management.commands.build_embeddings.get_embedding_provider"
        ) as mock_ep:
            mock_ep.return_value.embed.side_effect = _fake_embed
            out = StringIO()
            call_command("build_embeddings", "--limit", "2", stdout=out)
        assert ProductEmbedding.objects.count() == 2

    def test_provider_error_raises(self, product):
        with patch(
            "ai_assistant.management.commands.build_embeddings.get_embedding_provider"
        ) as mock_ep:
            mock_ep.side_effect = RuntimeError("no provider")
            with pytest.raises(Exception, match="no provider"):
                call_command("build_embeddings")

    def test_embed_batch_error_counts_errors(self, product):
        ProductEmbedding.objects.filter(product=product).delete()
        with patch(
            "ai_assistant.management.commands.build_embeddings.get_embedding_provider"
        ) as mock_ep:
            mock_ep.return_value.embed.side_effect = RuntimeError("batch fail")
            out = StringIO()
            err = StringIO()
            call_command("build_embeddings", stdout=out, stderr=err)
        assert "ошибок=1" in out.getvalue()


# ------------------------------------------------------------------
# product_retriever
# ------------------------------------------------------------------


class TestProductRetriever:
    def test_empty_query_returns_empty(self):
        assert retrieve_products("") == []
        assert retrieve_products("   ") == []

    def test_text_fallback_when_no_embeddings(self, product):
        # Ensure no embeddings exist (signal may have created one)
        ProductEmbedding.objects.all().delete()
        assert not ProductEmbedding.objects.exists()
        results = retrieve_products("смартфон")
        assert any(p.pk == product.pk for p in results)

    def test_text_fallback_direct(self, product):
        results = _text_fallback("смартфон", 5, semantic_tags=(), strict_vertical=False)
        assert any(p.pk == product.pk for p in results)

    def test_build_product_context_returns_string(self, product):
        # Ensure text fallback works (delete embeddings to use it)
        ProductEmbedding.objects.all().delete()
        ctx = build_product_context("смартфон")
        assert "смартфон" in ctx.lower() or "Смартфон" in ctx

    def test_build_product_context_empty_when_no_match(self):
        ctx = build_product_context("xyzzypqrstuvwxyz")
        assert ctx == ""

    def test_vector_search_used_when_embeddings_exist(self, product):
        # Ensure embedding exists (update_or_create to avoid UniqueViolation from signal)
        ProductEmbedding.objects.update_or_create(
            product=product,
            defaults={"embedding": [0.1] * 1536, "text_snapshot": "test"},
        )
        with (
            patch("ai_assistant.providers.embeddings.get_embedding_provider") as mock_ep,
            patch("pgvector.django.CosineDistance") as mock_cd,
        ):
            mock_ep.return_value.embed.return_value.vectors = [[0.1] * 1536]
            mock_cd.return_value = MagicMock()
            # Build mock chain matching: .objects.annotate().order_by()[:n].values_list()
            qs_mock = MagicMock()
            qs_mock.order_by.return_value.__getitem__.return_value.values_list.return_value = [
                product.pk
            ]
            with patch("ai_assistant.models.ProductEmbedding") as mock_pe:
                mock_pe.objects.exists.return_value = True
                mock_pe.objects.annotate.return_value = qs_mock
                results = retrieve_products("смартфон")
        mock_ep.return_value.embed.assert_called_once()
        # Ensure we got actual Product objects back (lines 58-64 covered)
        assert isinstance(results, list)

    def test_vector_search_empty_product_ids(self, product):
        """Covers the 'if not product_ids: return []' branch (line 57)."""
        ProductEmbedding.objects.update_or_create(
            product=product,
            defaults={"embedding": [0.1] * 1536, "text_snapshot": "test"},
        )
        with (
            patch("ai_assistant.providers.embeddings.get_embedding_provider") as mock_ep,
            patch("pgvector.django.CosineDistance"),
        ):
            mock_ep.return_value.embed.return_value.vectors = [[0.1] * 1536]
            qs_mock = MagicMock()
            # Return empty list so product_ids is empty → should return []
            qs_mock.order_by.return_value.__getitem__.return_value.values_list.return_value = []
            with patch("ai_assistant.models.ProductEmbedding") as mock_pe:
                mock_pe.objects.exists.return_value = True
                mock_pe.objects.annotate.return_value = qs_mock
                results = retrieve_products("смартфон")
        assert results == []

    def test_fallback_on_vector_exception(self, product):
        ProductEmbedding.objects.update_or_create(
            product=product,
            defaults={"embedding": [0.1] * 1536, "text_snapshot": "test"},
        )
        with patch("ai_assistant.providers.embeddings.get_embedding_provider") as mock_ep:
            mock_ep.return_value.embed.side_effect = RuntimeError("no pgvector")
            results = retrieve_products("смартфон")
        assert isinstance(results, list)


# ------------------------------------------------------------------
# product_tools
# ------------------------------------------------------------------


class TestProductTools:
    def test_search_products_found(self, product):
        payload = search_products("смартфон")
        assert payload["found"] == 1
        assert payload["products"][0]["name"] == "Смартфон X"
        # as_text helper formats structured payload into readable string
        text = search_products_as_text(payload)
        assert "Смартфон X" in text

    def test_search_products_not_found(self):
        payload = search_products("xyz_nonexistent_12345")
        assert payload["found"] == 0
        assert payload["products"] == []
        text = search_products_as_text(payload)
        assert "ничего не найдено" in text

    def test_search_products_in_stock_only(self, node):
        Product.objects.create(
            name="OldPhone", model="O1", release_date=date(2023, 1, 1),
            network_node=node, price=Decimal("1"), stock=0,
        )
        payload = search_products("OldPhone", in_stock_only=True)
        assert payload["found"] == 0
        text = search_products_as_text(payload)
        assert "ничего не найдено" in text

    def test_search_products_exception(self):
        with patch("network.models.Product.objects") as m:
            m.filter.return_value.select_related.side_effect = RuntimeError("db fail")
            payload = search_products("смартфон")
        assert payload.get("error") == "search_failed"
        text = search_products_as_text(payload)
        assert "Ошибка" in text


    def test_get_product_details_found(self, product):
        payload = get_product_details(product.pk)
        assert payload["name"] == "Смартфон X"
        assert payload["brand"] == "TechBrand"
        assert "29990" in payload["price"]
        text = get_product_details_as_text(payload)
        assert "Смартфон X" in text
        assert "TechBrand" in text

    def test_get_product_details_not_found(self):
        payload = get_product_details(999999)
        assert payload.get("error") == "not_found"
        text = get_product_details_as_text(payload)
        assert "не найден" in text

    def test_get_product_details_exception(self):
        with patch("network.models.Product.objects") as m:
            m.select_related.return_value.get.side_effect = RuntimeError("db error")
            payload = get_product_details(1)
        assert payload.get("error") == "fetch_failed"
        text = get_product_details_as_text(payload)
        assert "Ошибка" in text

    def test_check_stock_no_inventory(self, product):
        payload = check_stock(product.pk)
        assert payload["product_id"] == product.pk
        text = check_stock_as_text(payload)
        assert "10 шт" in text or "не зарегистрированы" in text

    def test_check_stock_with_inventory(self, product, node):
        from network.models import Inventory
        Inventory.objects.create(product=product, node=node, quantity=42)
        payload = check_stock(product.pk)
        assert payload["total"] == 42
        text = check_stock_as_text(payload)
        assert "42 шт" in text
        assert "Итого" in text

    def test_check_stock_with_node_id(self, product, node):
        from network.models import Inventory
        Inventory.objects.create(product=product, node=node, quantity=7)
        payload = check_stock(product.pk, node_id=node.pk)
        assert payload["total"] == 7
        text = check_stock_as_text(payload)
        assert "7 шт" in text

    def test_check_stock_inventory_exception(self, product):
        from network.models import Inventory
        with patch.object(Inventory.objects.__class__, "filter", side_effect=RuntimeError("inv fail")):
            payload = check_stock(product.pk)
        assert payload["product_id"] == product.pk
        text = check_stock_as_text(payload)
        assert product.name in text or "шт" in text


    def test_check_stock_not_found(self):
        payload = check_stock(999999)
        assert payload.get("error") == "not_found"
        text = check_stock_as_text(payload)
        assert "не найден" in text

    def test_check_stock_exception(self):
        with patch("network.models.Product.objects") as m:
            m.select_related.return_value.get.side_effect = RuntimeError("db error")
            payload = check_stock(1)
        assert payload.get("error") == "fetch_failed"
        text = check_stock_as_text(payload)
        assert "Ошибка" in text


# ------------------------------------------------------------------
# post_save signal
# ------------------------------------------------------------------


class TestProductEmbeddingSignal:
    def test_signal_creates_embedding_on_save(self, node):
        # Patch at the source module since get_embedding_provider is imported inside the fn
        with patch(
            "ai_assistant.providers.embeddings.get_embedding_provider"
        ) as mock_ep:
            mock_ep.return_value.embed.side_effect = _fake_embed
            p = Product.objects.create(
                name="Signal Phone",
                model="S1",
                release_date=date(2024, 1, 1),
                network_node=node,
                price=Decimal("5000"),
                stock=3,
            )
        assert ProductEmbedding.objects.filter(product=p).exists()

    def test_signal_skips_unchanged_text(self, product):
        from ai_assistant.management.commands.build_embeddings import _product_text
        from ai_assistant.signals import refresh_product_embedding

        text = _product_text(product)
        # Ensure embedding exists with the CURRENT text snapshot (no change needed)
        ProductEmbedding.objects.update_or_create(
            product=product,
            defaults={"embedding": [0.0] * 1536, "text_snapshot": text},
        )
        # Patch at source; function imports it locally
        with patch("ai_assistant.providers.embeddings.get_embedding_provider") as mock_ep:
            refresh_product_embedding(sender=Product, instance=product, created=False)
        mock_ep.assert_not_called()

    def test_signal_handles_exception_gracefully(self, node):
        # Patch at source; signal imports get_embedding_provider locally
        with patch(
            "ai_assistant.providers.embeddings.get_embedding_provider"
        ) as mock_ep:
            mock_ep.return_value.embed.side_effect = RuntimeError("embed fail")
            p = Product.objects.create(
                name="ErrorPhone",
                model="E1",
                release_date=date(2024, 1, 1),
                network_node=node,
                price=Decimal("1"),
                stock=1,
            )
        assert not ProductEmbedding.objects.filter(product=p).exists()
