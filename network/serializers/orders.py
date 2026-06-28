"""
Сериализаторы для заказов и возвратов: Order, OrderItem, ReturnRequest.
"""

from __future__ import annotations

from rest_framework import serializers

from network.models import Order, OrderItem, ReturnRequest


class OrderItemSerializer(serializers.ModelSerializer):
    """Сериализатор позиции заказа."""

    product_name = serializers.SerializerMethodField()
    line_total = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = OrderItem
        fields = ["id", "product", "product_name", "quantity", "unit_price", "line_total"]

    def get_product_name(self, obj: OrderItem) -> str:
        return str(obj.product.name)

    def get_line_total(self, obj: OrderItem) -> str:
        return str(obj.line_total)


class OrderSerializer(serializers.ModelSerializer):
    """Сериализатор заказа (полный, для чтения)."""

    items = OrderItemSerializer(many=True, read_only=True)
    status_display = serializers.SerializerMethodField()
    seller_node_name = serializers.SerializerMethodField()
    buyer_display = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = Order
        fields = [
            "id",
            "buyer",
            "buyer_display",
            "seller_node",
            "seller_node_name",
            "status",
            "status_display",
            "total_amount",
            "currency",
            "note",
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_status_display(self, obj: Order) -> str:
        return obj.get_status_display()  # type: ignore[attr-defined]

    def get_seller_node_name(self, obj: Order) -> str:
        return str(obj.seller_node.name)

    def get_buyer_display(self, obj: Order) -> str:
        user = obj.buyer
        if user is None:
            return "—"
        full_name = f"{user.first_name} {user.last_name}".strip()
        return full_name if full_name else user.email


class OrderWriteSerializer(serializers.ModelSerializer):
    """Сериализатор для создания/обновления заказа."""

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = Order
        fields = [
            "id",
            "buyer",
            "seller_node",
            "status",
            "total_amount",
            "currency",
            "note",
        ]


class ReturnRequestSerializer(serializers.ModelSerializer):
    """Сериализатор заявки на возврат (полный, для чтения)."""

    reason_display = serializers.SerializerMethodField()
    status_display = serializers.SerializerMethodField()
    product_name = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = ReturnRequest
        fields = [
            "id",
            "order",
            "product",
            "product_name",
            "buyer",
            "node",
            "reason",
            "reason_display",
            "status",
            "status_display",
            "description",
            "resolution_note",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_reason_display(self, obj: ReturnRequest) -> str:
        return obj.get_reason_display()  # type: ignore[attr-defined]

    def get_status_display(self, obj: ReturnRequest) -> str:
        return obj.get_status_display()  # type: ignore[attr-defined]

    def get_product_name(self, obj: ReturnRequest) -> str:
        return str(obj.product.name)


class ReturnRequestWriteSerializer(serializers.ModelSerializer):
    """Сериализатор для создания/обновления заявки на возврат."""

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = ReturnRequest
        fields = [
            "id",
            "order",
            "product",
            "buyer",
            "node",
            "reason",
            "status",
            "description",
            "resolution_note",
        ]
