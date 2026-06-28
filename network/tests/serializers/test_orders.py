"""
Тесты сериализаторов заказов и возвратов:
OrderItemSerializer, OrderSerializer, OrderWriteSerializer,
ReturnRequestSerializer, ReturnRequestWriteSerializer.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from network.models import Order, OrderItem, ReturnRequest
from network.serializers.orders import (
    OrderItemSerializer,
    OrderSerializer,
    OrderWriteSerializer,
    ReturnRequestSerializer,
    ReturnRequestWriteSerializer,
)
from network.tests.factories import FactoryNodeFactory, ProductFactory, UserFactory


# ---------------------------------------------------------------------------
# OrderItemSerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestOrderItemSerializer:
    """Тесты OrderItemSerializer — поля product_name и line_total."""

    def _make_item(self, qty: int = 3, price: str = "200.00") -> OrderItem:
        node = FactoryNodeFactory()
        product = ProductFactory(name="Телефон", network_node=node)
        order = Order.objects.create(seller_node=node)
        return OrderItem.objects.create(
            order=order, product=product,
            quantity=qty, unit_price=Decimal(price),
        )

    def test_fields_present(self) -> None:
        item = self._make_item()
        data = OrderItemSerializer(item).data
        assert set(data.keys()) == {"id", "product", "product_name", "quantity", "unit_price", "line_total"}

    def test_product_name(self) -> None:
        item = self._make_item()
        assert OrderItemSerializer(item).data["product_name"] == "Телефон"

    def test_line_total(self) -> None:
        item = self._make_item(qty=3, price="200.00")
        assert OrderItemSerializer(item).data["line_total"] == "600.00"

    def test_line_total_single_unit(self) -> None:
        item = self._make_item(qty=1, price="99.99")
        assert OrderItemSerializer(item).data["line_total"] == "99.99"


# ---------------------------------------------------------------------------
# OrderSerializer (read)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestOrderSerializer:
    """Тесты OrderSerializer (для чтения)."""

    def _make_order(self) -> Order:
        node = FactoryNodeFactory()
        user = UserFactory()
        return Order.objects.create(seller_node=node, buyer=user)

    def test_fields_present(self) -> None:
        order = self._make_order()
        data = OrderSerializer(order).data
        expected = {
            "id", "buyer", "seller_node", "seller_node_name",
            "status", "status_display", "total_amount", "currency",
            "note", "items", "created_at", "updated_at",
        }
        assert expected.issubset(set(data.keys()))

    def test_seller_node_name_populated(self) -> None:
        node = FactoryNodeFactory(name="Завод X")
        order = Order.objects.create(seller_node=node)
        assert OrderSerializer(order).data["seller_node_name"] == "Завод X"

    def test_status_display_is_human_readable(self) -> None:
        order = self._make_order()
        data = OrderSerializer(order).data
        assert data["status_display"] != ""

    def test_items_list_empty_by_default(self) -> None:
        order = self._make_order()
        assert OrderSerializer(order).data["items"] == []

    def test_created_at_is_read_only(self) -> None:
        assert "created_at" in OrderSerializer.Meta.read_only_fields  # type: ignore[attr-defined]

    def test_items_nested(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(network_node=node)
        order = Order.objects.create(seller_node=node)
        OrderItem.objects.create(order=order, product=product, quantity=1, unit_price=Decimal("50.00"))
        data = OrderSerializer(order).data
        assert len(data["items"]) == 1
        assert data["items"][0]["product_name"] == product.name


# ---------------------------------------------------------------------------
# OrderWriteSerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestOrderWriteSerializer:
    """Тесты OrderWriteSerializer (для создания/обновления)."""

    def test_valid_data(self) -> None:
        node = FactoryNodeFactory()
        user = UserFactory()
        data = {
            "buyer": user.pk,
            "seller_node": node.pk,  # type: ignore[attr-defined]
            "status": "PENDING",
            "currency": "RUB",
        }
        s = OrderWriteSerializer(data=data)
        assert s.is_valid(), s.errors

    def test_fields_present(self) -> None:
        field_names = set(OrderWriteSerializer().fields.keys())
        assert {"buyer", "seller_node", "status", "total_amount", "currency", "note"}.issubset(field_names)


# ---------------------------------------------------------------------------
# ReturnRequestSerializer (read)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestReturnRequestSerializer:
    """Тесты ReturnRequestSerializer (для чтения)."""

    def _make_return(self) -> ReturnRequest:
        node = FactoryNodeFactory()
        user = UserFactory()
        product = ProductFactory(network_node=node)
        order = Order.objects.create(seller_node=node, buyer=user)
        return ReturnRequest.objects.create(
            order=order, product=product, buyer=user, node=node,
            reason=ReturnRequest.Reason.DEFECT,
        )

    def test_fields_present(self) -> None:
        ret = self._make_return()
        data = ReturnRequestSerializer(ret).data
        expected = {
            "id", "order", "product", "product_name", "buyer", "node",
            "reason", "reason_display", "status", "status_display",
            "description", "resolution_note", "created_at", "updated_at",
        }
        assert expected.issubset(set(data.keys()))

    def test_product_name_populated(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(name="Сломан", network_node=node)
        user = UserFactory()
        order = Order.objects.create(seller_node=node, buyer=user)
        ret = ReturnRequest.objects.create(
            order=order, product=product, buyer=user, node=node,
            reason=ReturnRequest.Reason.DEFECT,
        )
        assert ReturnRequestSerializer(ret).data["product_name"] == "Сломан"

    def test_reason_display_is_human_readable(self) -> None:
        ret = self._make_return()
        data = ReturnRequestSerializer(ret).data
        assert data["reason_display"] != ""
        assert data["reason_display"] != ReturnRequest.Reason.DEFECT

    def test_status_display_is_human_readable(self) -> None:
        ret = self._make_return()
        data = ReturnRequestSerializer(ret).data
        assert data["status_display"] != ""

    def test_created_at_is_read_only(self) -> None:
        assert "created_at" in ReturnRequestSerializer.Meta.read_only_fields  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# ReturnRequestWriteSerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestReturnRequestWriteSerializer:
    """Тесты ReturnRequestWriteSerializer (для создания/обновления)."""

    def test_valid_data(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(network_node=node)
        user = UserFactory()
        order = Order.objects.create(seller_node=node, buyer=user)
        data = {
            "order": order.pk,
            "product": product.pk,  # type: ignore[attr-defined]
            "buyer": user.pk,
            "node": node.pk,  # type: ignore[attr-defined]
            "reason": ReturnRequest.Reason.DEFECT,
            "description": "Товар сломан при доставке",
        }
        s = ReturnRequestWriteSerializer(data=data)
        assert s.is_valid(), s.errors

    def test_fields_present(self) -> None:
        field_names = set(ReturnRequestWriteSerializer().fields.keys())
        assert {"order", "product", "buyer", "node", "reason", "status", "resolution_note"}.issubset(field_names)
