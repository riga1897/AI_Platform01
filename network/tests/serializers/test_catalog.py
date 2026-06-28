"""
Тесты сериализаторов каталога: CategorySerializer, ProductSerializer,
ProductWriteSerializer, SupplierCatalogProductSerializer.
"""

from __future__ import annotations

import pytest

from network.models import Category, Product
from network.serializers.catalog import (
    CategorySerializer,
    ProductSerializer,
    ProductWriteSerializer,
    SupplierCatalogProductSerializer,
)
from network.tests.factories import FactoryNodeFactory, ProductFactory


# ---------------------------------------------------------------------------
# CategorySerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestCategorySerializer:
    """Тесты сериализатора CategorySerializer."""

    def _make_category(self, name: str = "Электроника", parent=None) -> Category:
        return Category.objects.create(name=name, parent=parent)

    def test_fields_present(self) -> None:
        cat = self._make_category()
        data = CategorySerializer(cat).data
        assert set(data.keys()) == {"id", "name", "slug", "description", "parent", "children_count"}

    def test_slug_is_read_only(self) -> None:
        serializer = CategorySerializer()
        assert "slug" in serializer.Meta.read_only_fields

    def test_children_count_zero_for_leaf(self) -> None:
        cat = self._make_category("Без детей")
        assert CategorySerializer(cat).data["children_count"] == 0

    def test_children_count_nonzero(self) -> None:
        parent = self._make_category("Родитель")
        self._make_category("Ребёнок 1", parent=parent)
        self._make_category("Ребёнок 2", parent=parent)
        assert CategorySerializer(parent).data["children_count"] == 2

    def test_parent_field_is_pk(self) -> None:
        parent = self._make_category("Родитель")
        child = self._make_category("Дочь", parent=parent)
        assert CategorySerializer(child).data["parent"] == parent.pk  # type: ignore[attr-defined]

    def test_slug_auto_generated(self) -> None:
        cat = self._make_category("Смартфоны")
        assert CategorySerializer(cat).data["slug"] != ""

    def test_write_with_explicit_slug_ignores_it(self) -> None:
        data = {"name": "Планшеты", "slug": "custom-slug", "description": ""}
        serializer = CategorySerializer(data=data)
        assert serializer.is_valid(), serializer.errors
        instance = serializer.save()
        assert instance.slug != "custom-slug"


# ---------------------------------------------------------------------------
# ProductSerializer (read)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestProductSerializer:
    """Тесты сериализатора ProductSerializer (для чтения)."""

    def test_fields_present(self) -> None:
        product = ProductFactory()
        data = ProductSerializer(product).data
        expected_keys = {
            "id", "name", "model", "sku", "brand", "category", "category_name",
            "description", "price", "currency", "price_display",
            "stock", "image_url", "release_date", "network_node",
        }
        assert expected_keys.issubset(set(data.keys()))

    def test_price_display_rub(self) -> None:
        node = FactoryNodeFactory()
        product = Product.objects.create(
            name="Тест", model="M1", network_node=node,
            price="999.00", currency="RUB", release_date="2024-01-15",
        )
        data = ProductSerializer(product).data
        assert "₽" in data["price_display"]

    def test_price_display_usd(self) -> None:
        node = FactoryNodeFactory()
        product = Product.objects.create(
            name="Тест", model="M2", network_node=node,
            price="10.00", currency="USD", release_date="2024-01-15",
        )
        assert "$" in ProductSerializer(product).data["price_display"]

    def test_price_display_eur(self) -> None:
        node = FactoryNodeFactory()
        product = Product.objects.create(
            name="Тест", model="M3", network_node=node,
            price="10.00", currency="EUR", release_date="2024-01-15",
        )
        assert "€" in ProductSerializer(product).data["price_display"]

    def test_category_name_populated(self) -> None:
        cat = Category.objects.create(name="Гаджеты")
        node = FactoryNodeFactory()
        product = Product.objects.create(
            name="Гаджет", model="G1", network_node=node,
            category=cat, release_date="2024-01-15",
        )
        data = ProductSerializer(product).data
        assert data["category_name"] == "Гаджеты"

    def test_category_name_none_when_no_category(self) -> None:
        product = ProductFactory()
        product.category = None
        product.save()
        assert ProductSerializer(product).data["category_name"] is None

    def test_b2b_price_absent_for_unauthenticated(self) -> None:
        product = ProductFactory()
        data = ProductSerializer(product, context={"request": None}).data
        assert "b2b_price" not in data

    def test_serialization_basic_fields(self) -> None:
        product = ProductFactory(name="Телефон", model="X100")
        data = ProductSerializer(product).data
        assert data["name"] == "Телефон"
        assert data["model"] == "X100"


# ---------------------------------------------------------------------------
# ProductWriteSerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestProductWriteSerializer:
    """Тесты сериализатора ProductWriteSerializer (для создания/обновления)."""

    def test_valid_data_with_category(self) -> None:
        node = FactoryNodeFactory()
        cat = Category.objects.create(name="Ноутбуки")
        data = {
            "name": "Ноутбук Pro",
            "model": "LP-1",
            "release_date": "2024-01-15",
            "network_node": node.pk,  # type: ignore[attr-defined]
            "category": cat.pk,  # type: ignore[attr-defined]
        }
        s = ProductWriteSerializer(data=data)
        assert s.is_valid(), s.errors

    def test_category_required_on_create(self) -> None:
        node = FactoryNodeFactory()
        data = {
            "name": "Без категории",
            "model": "NC-1",
            "release_date": "2024-01-15",
            "network_node": node.pk,  # type: ignore[attr-defined]
        }
        s = ProductWriteSerializer(data=data)
        assert not s.is_valid()
        assert "category" in s.errors

    def test_category_not_required_on_update(self) -> None:
        product = ProductFactory()
        data = {"name": "Обновлённый", "model": product.model, "network_node": product.network_node.pk}  # type: ignore[attr-defined]
        s = ProductWriteSerializer(instance=product, data=data, partial=True)
        assert s.is_valid(), s.errors

    def test_fields_present(self) -> None:
        s = ProductWriteSerializer()
        field_names = set(s.fields.keys())
        assert {"name", "model", "price", "network_node", "category"}.issubset(field_names)


# ---------------------------------------------------------------------------
# SupplierCatalogProductSerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestSupplierCatalogProductSerializer:
    """Тесты SupplierCatalogProductSerializer — содержит вложенный supplier."""

    def test_supplier_field_present(self) -> None:
        product = ProductFactory()
        data = SupplierCatalogProductSerializer(product).data
        assert "supplier" in data

    def test_supplier_contains_node_fields(self) -> None:
        node = FactoryNodeFactory(name="Завод-Поставщик", city="Москва")
        product = ProductFactory(network_node=node)
        supplier = SupplierCatalogProductSerializer(product).data["supplier"]
        assert supplier is not None
        assert supplier["name"] == "Завод-Поставщик"
        assert "node_type" in supplier
        assert "city" in supplier

    def test_supplier_none_when_no_node(self) -> None:
        product = ProductFactory()
        product.network_node = None  # type: ignore[assignment]
        data = SupplierCatalogProductSerializer(product).data
        assert data["supplier"] is None
