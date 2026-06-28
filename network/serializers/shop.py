"""
Сериализаторы для AI Shop (публичный shopper-API).

Эндпоинты shop'а — отдельные, чтобы не ломать существующие
B2B/Employee сериализаторы и пермишены.
"""

from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal

from django.db.models import F
from rest_framework import serializers

from network.models import Inventory, Order, OrderItem, Product, StockMovement
from network.serializers.orders import OrderItemSerializer


class CheckoutItemSerializer(serializers.Serializer):
    """Одна позиция в запросе на checkout."""

    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1)


class CheckoutRequestSerializer(serializers.Serializer):
    """Запрос на оформление заказа из корзины."""

    items = serializers.ListField(
        child=CheckoutItemSerializer(),
        min_length=1,
        max_length=100,
    )
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000, default="")

    def validate_items(self, value: list[dict]) -> list[dict]:
        if not value:
            raise serializers.ValidationError("Корзина пуста.")
        return value


class CheckoutOrderSerializer(serializers.ModelSerializer):
    """Сериализатор заказа для ответа checkout / my-orders."""

    items = OrderItemSerializer(many=True, read_only=True)
    status_display = serializers.SerializerMethodField()
    seller_node_name = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = Order
        fields = [
            "id",
            "buyer",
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
        read_only_fields = fields

    def get_status_display(self, obj: Order) -> str:
        return obj.get_status_display()  # type: ignore[attr-defined]

    def get_seller_node_name(self, obj: Order) -> str:
        return str(obj.seller_node.name)


def build_orders_from_cart(*, buyer, items: list[dict], note: str) -> list[Order]:
    """
    Создаёт один или несколько Order + OrderItems из корзины.

    Если товары принадлежат разным узлам сети (продавцам), создаётся
    по одному Order на каждый seller_node — по порядку первого появления
    соответствующего продавца в корзине.

    Логика:
    - все продукты должны существовать (иначе ValidationError),
    - суммарный requested_qty агрегируется по product_id, затем проверяется
      product.stock >= total_requested — предотвращает oversell при дублирующихся
      строках одного товара в корзине,
    - select_for_update() предотвращает гонку при параллельных checkout-ах,
    - товары группируются по seller_node; на каждый seller_node создаётся
      отдельный Order,
    - currency берётся от первого продукта каждой группы,
    - unit_price снапшотится из Product.price на момент checkout,
    - total_amount = сумма line_total позиций группы,
    - статус = PENDING,
    - Product.stock уменьшается через F-expression на суммарный qty,
    - создаётся StockMovement типа OUT на каждую позицию заказа.

    Вызывается ВНУТРИ transaction.atomic в view.
    """
    product_ids = [it["product_id"] for it in items]
    products = {
        p.pk: p
        for p in Product.objects.select_for_update().filter(pk__in=product_ids)
    }

    missing = [pid for pid in product_ids if pid not in products]
    if missing:
        raise serializers.ValidationError(
            {"items": [f"Товар с id={pid} не найден." for pid in missing]}
        )

    requested_qty: dict[int, int] = {}
    for it in items:
        pid = it["product_id"]
        requested_qty[pid] = requested_qty.get(pid, 0) + it["quantity"]

    for pid, total_qty in requested_qty.items():
        product = products[pid]
        if product.stock < total_qty:
            raise serializers.ValidationError(
                {
                    "items": [
                        f"Недостаточно товара {product.name} (доступно {product.stock})"
                    ]
                }
            )

    # Group items by seller_node, preserving first-appearance order
    seller_groups: OrderedDict[int, list[tuple[Product, int, Decimal]]] = OrderedDict()
    seller_currency: dict[int, str] = {}
    for it in items:
        product = products[it["product_id"]]
        node_pk = product.network_node_id
        if node_pk not in seller_groups:
            seller_groups[node_pk] = []
            seller_currency[node_pk] = product.currency
        seller_groups[node_pk].append((product, it["quantity"], product.price))

    orders: list[Order] = []
    all_order_items: list[tuple[OrderItem, Product, int]] = []

    for node_pk, line_specs in seller_groups.items():
        total = Decimal("0.00")
        for _, qty, unit_price in line_specs:
            total += unit_price * qty

        currency = seller_currency[node_pk]
        seller_node = line_specs[0][0].network_node

        order = Order.objects.create(
            buyer=buyer,
            seller_node=seller_node,
            status=Order.Status.PENDING,
            total_amount=total,
            currency=currency,
            note=note or "",
        )
        created_items = OrderItem.objects.bulk_create(
            [
                OrderItem(order=order, product=p, quantity=q, unit_price=u)
                for p, q, u in line_specs
            ]
        )
        for order_item, (product, qty, _) in zip(created_items, line_specs, strict=True):
            all_order_items.append((order_item, product, qty))
        orders.append(order)

    # Deduct stock for all products across all orders
    for pid, total_qty in requested_qty.items():
        Product.objects.filter(pk=pid).update(stock=F("stock") - total_qty)

    # Create StockMovements for every order item
    for order_item, product, qty in all_order_items:
        inventory, _ = Inventory.objects.get_or_create(
            node=product.network_node,
            product=product,
            defaults={"quantity": 0},
        )
        StockMovement.objects.create(
            inventory=inventory,
            movement_type=StockMovement.MovementType.OUT,
            quantity=-qty,
            note=f"Списание по заказу #{order_item.order_id}",
            order_item=order_item,
        )

    return orders
