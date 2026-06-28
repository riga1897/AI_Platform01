"""
Фильтры для API приложения network.

Определяет классы фильтрации для всех основных моделей домена.
"""

from __future__ import annotations

from django_filters import rest_framework as filters

from network.models import Category, Inventory, NetworkNode, Order, Product, ReturnRequest


class NetworkNodeFilter(filters.FilterSet):
    """Фильтр для модели NetworkNode."""

    country = filters.CharFilter(field_name="country", lookup_expr="iexact", label="Страна")
    city = filters.CharFilter(field_name="city", lookup_expr="icontains", label="Город")
    node_type = filters.CharFilter(field_name="node_type", lookup_expr="exact", label="Тип узла")
    hierarchy_level = filters.NumberFilter(field_name="hierarchy_level", label="Уровень иерархии")
    supplier = filters.NumberFilter(field_name="supplier__id", label="Поставщик (id)")
    parent = filters.NumberFilter(field_name="supplier__id", label="Поставщик (id, alias)")
    search = filters.CharFilter(field_name="name", lookup_expr="icontains", label="Поиск по названию")

    class Meta:
        model = NetworkNode
        fields: list[str] = ["country", "city", "node_type", "hierarchy_level", "supplier", "search"]


class CategoryFilter(filters.FilterSet):
    """Фильтр для модели Category."""

    name = filters.CharFilter(field_name="name", lookup_expr="icontains", label="Название")
    parent = filters.NumberFilter(field_name="parent__id", label="Родительская категория (id)")
    root_only = filters.BooleanFilter(
        field_name="parent",
        lookup_expr="isnull",
        label="Только корневые категории",
    )

    class Meta:
        model = Category
        fields: list[str] = ["name", "parent", "root_only"]


class ProductFilter(filters.FilterSet):
    """Фильтр для модели Product."""

    name = filters.CharFilter(field_name="name", lookup_expr="icontains", label="Название")
    brand = filters.CharFilter(field_name="brand", lookup_expr="icontains", label="Бренд")
    category = filters.NumberFilter(field_name="category__id", label="Категория (id)")
    network_node = filters.NumberFilter(field_name="network_node__id", label="Узел сети (id)")
    price_min = filters.NumberFilter(field_name="price", lookup_expr="gte", label="Цена от")
    price_max = filters.NumberFilter(field_name="price", lookup_expr="lte", label="Цена до")
    in_stock = filters.BooleanFilter(method="filter_in_stock", label="Только в наличии")

    class Meta:
        model = Product
        fields: list[str] = ["name", "brand", "category", "network_node", "price_min", "price_max", "in_stock"]

    def filter_in_stock(self, queryset, name, value):  # type: ignore[no-untyped-def]
        if value:
            return queryset.filter(stock__gt=0)
        return queryset


class OrderFilter(filters.FilterSet):
    """Фильтр для модели Order."""

    status = filters.CharFilter(field_name="status", lookup_expr="exact", label="Статус")
    seller_node = filters.NumberFilter(field_name="seller_node__id", label="Узел-продавец (id)")
    buyer = filters.NumberFilter(field_name="buyer__id", label="Покупатель (id)")
    created_after = filters.DateFilter(field_name="created_at", lookup_expr="date__gte", label="Создан после")
    created_before = filters.DateFilter(field_name="created_at", lookup_expr="date__lte", label="Создан до")

    class Meta:
        model = Order
        fields: list[str] = ["status", "seller_node", "buyer", "created_after", "created_before"]


class InventoryFilter(filters.FilterSet):
    """Фильтр для модели Inventory."""

    node = filters.NumberFilter(field_name="node__id", label="Узел сети (id)")
    product = filters.NumberFilter(field_name="product__id", label="Продукт (id)")
    low_stock = filters.BooleanFilter(method="filter_low_stock", label="Только с низким остатком")

    class Meta:
        model = Inventory
        fields: list[str] = ["node", "product", "low_stock"]

    def filter_low_stock(self, queryset, name, value):  # type: ignore[no-untyped-def]
        if value:
            from django.db.models import F

            return queryset.filter(quantity__lte=F("min_stock_level"))
        return queryset


class ReturnRequestFilter(filters.FilterSet):
    """Фильтр для модели ReturnRequest."""

    status = filters.CharFilter(field_name="status", lookup_expr="exact", label="Статус")
    reason = filters.CharFilter(field_name="reason", lookup_expr="exact", label="Причина")
    node = filters.NumberFilter(field_name="node__id", label="Узел сети (id)")
    product = filters.NumberFilter(field_name="product__id", label="Продукт (id)")

    class Meta:
        model = ReturnRequest
        fields: list[str] = ["status", "reason", "node", "product"]
