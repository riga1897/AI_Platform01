"""
Тесты сериализаторов склада:
InventorySerializer, StockMovementSerializer.
"""

from __future__ import annotations

import pytest

from network.models import Inventory, StockMovement
from network.serializers.warehouse import InventorySerializer, StockMovementSerializer
from network.tests.factories import FactoryNodeFactory, ProductFactory


# ---------------------------------------------------------------------------
# InventorySerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestInventorySerializer:
    """Тесты InventorySerializer."""

    def _make_inventory(self, quantity: int = 10, min_level: int = 5) -> Inventory:
        node = FactoryNodeFactory()
        product = ProductFactory(network_node=node)
        return Inventory.objects.create(node=node, product=product, quantity=quantity, min_stock_level=min_level)

    def test_fields_present(self) -> None:
        inv = self._make_inventory()
        data = InventorySerializer(inv).data
        assert set(data.keys()) == {"id", "node", "node_name", "product", "product_name", "quantity", "min_stock_level", "is_low_stock"}

    def test_node_name_populated(self) -> None:
        node = FactoryNodeFactory(name="Склад Центр")
        product = ProductFactory(network_node=node)
        inv = Inventory.objects.create(node=node, product=product, quantity=1)
        assert InventorySerializer(inv).data["node_name"] == "Склад Центр"

    def test_product_name_populated(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(name="Смартфон X", network_node=node)
        inv = Inventory.objects.create(node=node, product=product, quantity=1)
        assert InventorySerializer(inv).data["product_name"] == "Смартфон X"

    def test_is_low_stock_true(self) -> None:
        inv = self._make_inventory(quantity=2, min_level=5)
        assert InventorySerializer(inv).data["is_low_stock"] is True

    def test_is_low_stock_false(self) -> None:
        inv = self._make_inventory(quantity=20, min_level=5)
        assert InventorySerializer(inv).data["is_low_stock"] is False

    def test_is_low_stock_at_boundary(self) -> None:
        inv = self._make_inventory(quantity=5, min_level=5)
        assert InventorySerializer(inv).data["is_low_stock"] is True

    def test_quantity_value(self) -> None:
        inv = self._make_inventory(quantity=42)
        assert InventorySerializer(inv).data["quantity"] == 42


# ---------------------------------------------------------------------------
# StockMovementSerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestStockMovementSerializer:
    """Тесты StockMovementSerializer."""

    def _make_inventory(self) -> Inventory:
        node = FactoryNodeFactory()
        product = ProductFactory(network_node=node)
        return Inventory.objects.create(node=node, product=product, quantity=10)

    def test_fields_present(self) -> None:
        inv = self._make_inventory()
        movement = StockMovement.objects.create(
            inventory=inv, movement_type=StockMovement.MovementType.IN, quantity=5
        )
        data = StockMovementSerializer(movement).data
        assert set(data.keys()) == {"id", "inventory", "movement_type", "quantity", "note", "order_item", "created_at"}

    def test_created_at_is_read_only(self) -> None:
        assert "created_at" in StockMovementSerializer.Meta.read_only_fields  # type: ignore[attr-defined]

    def test_in_movement(self) -> None:
        inv = self._make_inventory()
        movement = StockMovement.objects.create(
            inventory=inv, movement_type=StockMovement.MovementType.IN, quantity=10
        )
        data = StockMovementSerializer(movement).data
        assert data["movement_type"] == "IN"
        assert data["quantity"] == 10

    def test_out_movement(self) -> None:
        inv = self._make_inventory()
        movement = StockMovement.objects.create(
            inventory=inv, movement_type=StockMovement.MovementType.OUT, quantity=-3
        )
        data = StockMovementSerializer(movement).data
        assert data["movement_type"] == "OUT"
        assert data["quantity"] == -3

    def test_adjustment_movement(self) -> None:
        inv = self._make_inventory()
        movement = StockMovement.objects.create(
            inventory=inv, movement_type=StockMovement.MovementType.ADJUSTMENT, quantity=0, note="Корректировка"
        )
        data = StockMovementSerializer(movement).data
        assert data["movement_type"] == "ADJUSTMENT"
        assert data["note"] == "Корректировка"

    def test_order_item_is_null_when_not_linked(self) -> None:
        inv = self._make_inventory()
        movement = StockMovement.objects.create(
            inventory=inv, movement_type=StockMovement.MovementType.IN, quantity=1
        )
        assert StockMovementSerializer(movement).data["order_item"] is None

    def test_valid_serializer_data(self) -> None:
        inv = self._make_inventory()
        data = {
            "inventory": inv.pk,  # type: ignore[attr-defined]
            "movement_type": "IN",
            "quantity": 5,
            "note": "",
        }
        s = StockMovementSerializer(data=data)
        assert s.is_valid(), s.errors
