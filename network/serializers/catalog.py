"""
Сериализаторы для каталога: Category, Product.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from network.models import Category, Product
from network.services.hierarchy import build_supplier_chain


class CategorySerializer(serializers.ModelSerializer):
    """Сериализатор для модели Category."""

    children_count = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = Category
        fields = ["id", "name", "slug", "description", "parent", "children_count"]
        read_only_fields = ["slug"]

    def get_children_count(self, obj: Category) -> int:
        return obj.children.count()  # type: ignore[union-attr]


class ProductSerializer(serializers.ModelSerializer):
    """Сериализатор для модели Product (полный, для чтения)."""

    category_name = serializers.SerializerMethodField()
    price_display = serializers.SerializerMethodField()
    b2b_price = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = Product
        fields = [
            "id",
            "name",
            "model",
            "sku",
            "brand",
            "category",
            "category_name",
            "description",
            "price",
            "currency",
            "price_display",
            "b2b_price",
            "stock",
            "image_url",
            "release_date",
            "network_node",
        ]

    def get_category_name(self, obj: Product) -> str | None:
        return obj.category.name if obj.category else None

    def get_price_display(self, obj: Product) -> str:
        symbols = {"RUB": "₽", "USD": "$", "EUR": "€"}
        symbol = symbols.get(obj.currency, obj.currency)
        return f"{obj.price} {symbol}"

    def get_b2b_price(self, obj: Product) -> str | None:
        """Возвращает оптовую цену только для B2B-пользователей с привязкой к организации."""
        request = self.context.get("request")
        if request is None or not request.user or not request.user.is_authenticated:
            return None
        try:
            profile = request.user.profile
        except AttributeError:
            return None
        if profile.account_type != "B2B" or not profile.organization:
            return None
        from network.services.b2b_pricing import get_b2b_price
        return str(get_b2b_price(obj, profile.organization))

    def to_representation(self, instance: Product) -> dict:
        """Убирает поле b2b_price из ответа для не-B2B пользователей."""
        data = super().to_representation(instance)
        request = self.context.get("request")
        is_b2b = False
        if request and request.user and request.user.is_authenticated:
            try:
                profile = request.user.profile
                is_b2b = profile.account_type == "B2B" and bool(profile.organization)
            except AttributeError:
                pass
        if not is_b2b:
            data.pop("b2b_price", None)
        return data


class SupplierNodeSerializer(serializers.Serializer):
    """Краткая карточка узла-поставщика для публичного каталога."""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    node_type = serializers.CharField(read_only=True)
    node_type_display = serializers.SerializerMethodField()
    hierarchy_level = serializers.IntegerField(read_only=True)
    city = serializers.CharField(read_only=True)
    country = serializers.CharField(read_only=True)
    supplier_chain = serializers.SerializerMethodField()

    def get_node_type_display(self, obj) -> str:  # type: ignore[no-untyped-def]
        return obj.get_node_type_display() if obj else ""

    def get_supplier_chain(self, obj) -> list[dict]:  # type: ignore[no-untyped-def]
        return build_supplier_chain(obj)


class SupplierCatalogProductSerializer(ProductSerializer):
    """
    Сериализатор товара в публичном каталоге поставщиков.
    Возвращает дополнительно вложенный объект `supplier` (узел-поставщик)
    с полями id/name/node_type/city/country, чтобы фронт мог отрисовать
    карточку без отдельного запроса.
    """

    supplier = serializers.SerializerMethodField()

    class Meta(ProductSerializer.Meta):
        fields = ProductSerializer.Meta.fields + ["supplier"]

    def get_supplier(self, obj: Product) -> dict | None:
        node = getattr(obj, "network_node", None)
        if node is None:
            return None
        return SupplierNodeSerializer(node).data


class ProductWriteSerializer(serializers.ModelSerializer):
    """
    Сериализатор для создания/обновления Product.

    При создании (POST) категория обязательна.
    При обновлении (PATCH/PUT) категорию можно не передавать.
    """

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = Product
        fields = [
            "id",
            "name",
            "model",
            "sku",
            "brand",
            "category",
            "description",
            "price",
            "currency",
            "stock",
            "image_url",
            "release_date",
            "network_node",
        ]

    def validate(self, attrs: dict) -> dict:
        if self.instance is None and not attrs.get("category"):
            raise serializers.ValidationError({"category": "Категория обязательна при создании товара."})
        return attrs
