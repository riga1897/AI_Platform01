"""
Сериализаторы для RFQ (заявки на поставку) и RFQItem.
"""

from __future__ import annotations

from rest_framework import serializers

from network.models import RFQ, RFQItem
from network.services.hierarchy import build_supplier_chain


class RFQItemSerializer(serializers.ModelSerializer):
    """Сериализатор позиции RFQ (чтение)."""

    product_name = serializers.SerializerMethodField()
    line_total = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = RFQItem
        fields = ["id", "product", "product_name", "quantity", "unit_price", "line_total", "note"]

    def get_product_name(self, obj: RFQItem) -> str:
        return str(obj.product.name)

    def get_line_total(self, obj: RFQItem) -> str:
        return str(obj.line_total)


class RFQItemWriteSerializer(serializers.ModelSerializer):
    """Сериализатор позиции RFQ для создания/обновления."""

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = RFQItem
        fields = ["id", "product", "quantity", "unit_price", "note"]


class RFQSerializer(serializers.ModelSerializer):
    """Сериализатор RFQ (полный, для чтения)."""

    items = RFQItemSerializer(many=True, read_only=True)
    status_display = serializers.SerializerMethodField()
    supplier_node_name = serializers.SerializerMethodField()
    supplier_node_chain = serializers.SerializerMethodField()
    buyer_org_name = serializers.SerializerMethodField()
    recommended_supplier = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = RFQ
        fields = [
            "id",
            "supplier_node",
            "supplier_node_name",
            "supplier_node_chain",
            "buyer_org",
            "buyer_org_name",
            "buyer_user",
            "status",
            "status_display",
            "note",
            "supplier_note",
            "recommended_supplier",
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_status_display(self, obj: RFQ) -> str:
        return obj.get_status_display()  # type: ignore[attr-defined]

    def get_supplier_node_name(self, obj: RFQ) -> str:
        return str(obj.supplier_node.name)

    def get_supplier_node_chain(self, obj: RFQ) -> list[dict]:
        return build_supplier_chain(obj.supplier_node)

    def get_buyer_org_name(self, obj: RFQ) -> str | None:
        return str(obj.buyer_org.name) if obj.buyer_org else None

    def get_recommended_supplier(self, obj: RFQ) -> dict | None:
        """
        Для DRAFT/SUBMITTED-заявок вычисляет рекомендованного поставщика
        на основе первого товара в позициях.
        """
        if obj.status not in (RFQ.Status.DRAFT, RFQ.Status.SUBMITTED):
            return None
        first_item = obj.items.select_related("product").first()
        if not first_item:
            return None
        from network.services.b2b_pricing import recommend_supplier
        from network.models import Inventory
        org = obj.buyer_org
        node = recommend_supplier(first_item.product, org)  # type: ignore[arg-type]
        if node is None:
            return None
        inv = Inventory.objects.filter(product=first_item.product, node=node).first()
        qty = inv.quantity if inv else 0
        return {
            "id": node.pk,
            "name": node.name,
            "node_type": node.node_type,
            "hierarchy_level": node.hierarchy_level,
            "city": node.city,
            "country": node.country,
            "quantity_available": qty,
            "explanation": (
                f"Ближайший склад с остатком {qty} ед. "
                f"для «{first_item.product.name}»"
            ),
        }


class RFQWriteSerializer(serializers.ModelSerializer):
    """Сериализатор для создания/обновления RFQ с вложенными позициями."""

    items = RFQItemWriteSerializer(many=True, required=False)
    # supplier_node необязателен при создании — если не передан, будет определён автоматически
    # через recommend_supplier в perform_create
    class _OptionalNodeField(serializers.PrimaryKeyRelatedField):
        def get_queryset(self):
            from network.models import NetworkNode
            return NetworkNode.objects.all()

    supplier_node = _OptionalNodeField(required=False, allow_null=True)

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = RFQ
        fields = [
            "id",
            "supplier_node",
            "buyer_org",
            "buyer_user",
            "status",
            "note",
            "supplier_note",
            "items",
        ]

    def create(self, validated_data: dict) -> RFQ:
        items_data = validated_data.pop("items", [])
        rfq = RFQ.objects.create(**validated_data)
        for item_data in items_data:
            RFQItem.objects.create(rfq=rfq, **item_data)
        return rfq

    def update(self, instance: RFQ, validated_data: dict) -> RFQ:
        items_data = validated_data.pop("items", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if items_data is not None:
            instance.items.all().delete()
            for item_data in items_data:
                RFQItem.objects.create(rfq=instance, **item_data)
        return instance


class RFQStatusUpdateSerializer(serializers.Serializer):
    """Сериализатор для смены статуса RFQ."""

    status = serializers.ChoiceField(choices=RFQ.Status.choices)
    supplier_note = serializers.CharField(required=False, allow_blank=True, max_length=2000)
