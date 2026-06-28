"""
Сериализаторы для склада: Inventory, StockMovement.
"""

from __future__ import annotations

from rest_framework import serializers

from network.models import Inventory, StockMovement


class InventorySerializer(serializers.ModelSerializer):
    """Сериализатор остатков на складе."""

    node_name = serializers.SerializerMethodField()
    product_name = serializers.SerializerMethodField()
    is_low_stock = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = Inventory
        fields = [
            "id",
            "node",
            "node_name",
            "product",
            "product_name",
            "quantity",
            "min_stock_level",
            "is_low_stock",
        ]

    def get_node_name(self, obj: Inventory) -> str:
        return str(obj.node.name)

    def get_product_name(self, obj: Inventory) -> str:
        return str(obj.product.name)

    def get_is_low_stock(self, obj: Inventory) -> bool:
        return obj.is_low_stock


class StockMovementSerializer(serializers.ModelSerializer):
    """Сериализатор движения товара."""

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = StockMovement
        fields = [
            "id",
            "inventory",
            "movement_type",
            "quantity",
            "note",
            "order_item",
            "created_at",
        ]
        read_only_fields = ["created_at"]
