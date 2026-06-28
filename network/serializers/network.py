"""
Сериализаторы для узлов торговой сети: NetworkNode.
"""

from __future__ import annotations

from rest_framework import serializers

from network.models import NetworkNode
from network.services.hierarchy import build_supplier_chain

from .catalog import ProductSerializer


class NetworkNodeSerializer(serializers.ModelSerializer):
    """Сериализатор для модели NetworkNode (полный, для чтения)."""

    products = ProductSerializer(many=True, read_only=True)
    supplier_name = serializers.SerializerMethodField()
    node_type_display = serializers.SerializerMethodField()
    supplier_chain = serializers.SerializerMethodField()
    clients_count = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = NetworkNode
        fields = [
            "id",
            "name",
            "node_type",
            "node_type_display",
            "hierarchy_level",
            "supplier",
            "supplier_name",
            "supplier_chain",
            "clients_count",
            "debt",
            "email",
            "country",
            "city",
            "street",
            "house_number",
            "products",
            "created_at",
        ]
        read_only_fields = ["debt", "hierarchy_level", "created_at"]

    def get_supplier_name(self, obj: NetworkNode) -> str | None:
        return str(obj.supplier.name) if obj.supplier else None

    def get_node_type_display(self, obj: NetworkNode) -> str:
        return obj.get_node_type_display()  # type: ignore[attr-defined,no-any-return]

    def get_supplier_chain(self, obj: NetworkNode) -> list[dict]:
        return build_supplier_chain(obj)

    def get_clients_count(self, obj: NetworkNode) -> int:
        cached = getattr(obj, "clients_count", None)
        if isinstance(cached, int):
            return cached
        return obj.clients.count()  # type: ignore[union-attr]


class NetworkNodeCreateUpdateSerializer(serializers.ModelSerializer):
    """Сериализатор для создания и обновления NetworkNode."""

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = NetworkNode
        fields = [
            "id",
            "name",
            "node_type",
            "hierarchy_level",
            "supplier",
            "debt",
            "email",
            "country",
            "city",
            "street",
            "house_number",
            "created_at",
        ]
        read_only_fields = ["debt", "hierarchy_level", "created_at"]
