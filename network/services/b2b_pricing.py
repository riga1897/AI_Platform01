"""
B2B-ценообразование и рекомендация поставщика.

get_b2b_price(product, organization) -> Decimal
    Возвращает оптовую цену с учётом ценового уровня организации.

recommend_supplier(product, organization) -> NetworkNode | None
    Находит ближайший (по иерархии) узел с ненулевым остатком товара.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from network.models import NetworkNode, Organization, Product

_TIER_DISCOUNTS: dict[str, Decimal] = {
    "RETAIL": Decimal("0.00"),
    "BRONZE": Decimal("0.05"),
    "SILVER": Decimal("0.10"),
    "GOLD": Decimal("0.15"),
}


def get_b2b_price(product: "Product", organization: "Organization") -> Decimal:
    """
    Рассчитывает оптовую цену товара для организации.

    Скидки по уровню:
    - RETAIL: 0% (розничная цена)
    - BRONZE: −5%
    - SILVER: −10%
    - GOLD: −15%

    Args:
        product: Товар каталога.
        organization: B2B-организация с ценовым уровнем.

    Returns:
        Цена после применения скидки, округлённая до 2 знаков.
    """
    discount = _TIER_DISCOUNTS.get(organization.price_tier, Decimal("0.00"))
    price = Decimal(str(product.price))
    return (price * (1 - discount)).quantize(Decimal("0.01"))


def recommend_supplier(
    product: "Product",
    organization: "Organization",
    node_type: str | None = None,
) -> "NetworkNode | None":
    """
    Рекомендует поставщика для B2B-заявки.

    Алгоритм:
    1. Ищем записи Inventory для данного товара с quantity > 0.
    2. Если задан node_type — фильтруем только узлы нужного типа.
    3. Среди них выбираем узел с наименьшим hierarchy_level (ближайший).
    4. При равенстве уровней — с наибольшим остатком (гарантия поставки).

    Args:
        product: Товар для заявки.
        organization: Организация-покупатель.
        node_type: Тип узла для фильтрации (FACTORY / RETAIL_NETWORK /
                   INDIVIDUAL_ENTREPRENEUR). Если None — тип не ограничен.

    Returns:
        Рекомендованный NetworkNode или None, если нет поставщиков с остатком.
    """
    from network.models import Inventory

    inventory_qs = (
        Inventory.objects.filter(product=product, quantity__gt=0)
        .select_related("node")
        .order_by("node__hierarchy_level", "-quantity")
    )
    if node_type is not None:
        inventory_qs = inventory_qs.filter(node__node_type=node_type)
    first = inventory_qs.first()
    return first.node if first is not None else None
