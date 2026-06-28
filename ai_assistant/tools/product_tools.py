"""
Инструменты для AI Shop: search_products, get_product_details, check_stock.

Каждая функция возвращает структурированный payload (dict) пригодный для
сериализации и передачи в tool-calling loop.
Вспомогательные функции ``*_as_text`` форматируют payload для читаемого вывода.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

_logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Типизированные структурированные payload.
# ---------------------------------------------------------------------------

def search_products(query: str, in_stock_only: bool = True) -> dict[str, Any]:
    """
    Поиск товаров по тексту запроса (имя / описание / бренд).

    Возвращает структурированный payload:
    ``{"query": str, "found": int, "products": list[dict]}``
    """
    from django.db.models import Q
    from network.models import Product

    try:
        qs = Product.objects.filter(
            Q(name__icontains=query)
            | Q(description__icontains=query)
            | Q(brand__icontains=query)
        ).select_related("category", "network_node")
        if in_stock_only:
            qs = qs.filter(stock__gt=0)
        products = list(qs[:10])
        return {
            "query": query,
            "found": len(products),
            "products": [
                {
                    "id": p.pk,
                    "name": p.name,
                    "brand": p.brand or "",
                    "price": str(p.price),
                    "currency": p.currency,
                    "stock": p.stock,
                    "category": p.category.name if p.category else "",
                }
                for p in products
            ],
        }
    except Exception:
        _logger.exception("search_products failed for query=%r", query)
        return {"query": query, "found": 0, "products": [], "error": "search_failed"}


def get_product_details(product_id: int) -> dict[str, Any]:
    """
    Полная карточка товара по ID.

    Возвращает структурированный payload с полями товара
    или ``{"error": "not_found"}`` если товар не найден.
    """
    from network.models import Product

    try:
        p = Product.objects.select_related("category", "network_node").get(pk=product_id)
        return {
            "id": p.pk,
            "name": p.name,
            "brand": p.brand or "",
            "model": p.model or "",
            "sku": p.sku or "",
            "category": p.category.name if p.category else "",
            "price": str(p.price),
            "currency": p.currency,
            "stock": p.stock,
            "description": (p.description[:300] if p.description else ""),
        }
    except Product.DoesNotExist:
        return {"id": product_id, "error": "not_found"}
    except Exception:
        _logger.exception("get_product_details failed for id=%s", product_id)
        return {"id": product_id, "error": "fetch_failed"}


def check_stock(product_id: int, node_id: int | None = None) -> dict[str, Any]:
    """
    Проверить остаток товара (по всей сети или на конкретном узле).

    Возвращает структурированный payload:
    ``{"product_id": int, "name": str, "supplier_stock": int, "nodes": list[dict], "total": int}``
    """
    from network.models import Inventory, Product

    try:
        p = Product.objects.select_related("network_node").get(pk=product_id)
    except Product.DoesNotExist:
        return {"product_id": product_id, "error": "not_found"}
    except Exception:
        _logger.exception("check_stock: Product lookup failed id=%s", product_id)
        return {"product_id": product_id, "error": "fetch_failed"}

    try:
        qs = Inventory.objects.filter(product=p).select_related("node")
        if node_id:
            qs = qs.filter(node_id=node_id)
        records = list(qs)
        nodes = [{"node": inv.node.name, "quantity": inv.quantity} for inv in records]
        total = sum(inv.quantity for inv in records)
        return {
            "product_id": p.pk,
            "name": p.name,
            "supplier_stock": p.stock,
            "nodes": nodes,
            "total": total,
        }
    except Exception:
        _logger.exception("check_stock: Inventory lookup failed id=%s", product_id)
        return {
            "product_id": p.pk,
            "name": p.name,
            "supplier_stock": p.stock,
            "nodes": [],
            "total": p.stock,
        }


# ---------------------------------------------------------------------------
# Хелперы форматирования текста для RAG-контекста и отображения.
# ---------------------------------------------------------------------------

def search_products_as_text(payload: dict[str, Any]) -> str:
    """Форматирует структурированный payload search_products в читаемый текст."""
    if payload.get("error"):
        return f"Ошибка при поиске товаров: {payload['error']}"
    query = payload.get("query", "")
    products = payload.get("products", [])
    if not products:
        return f"По запросу «{query}» ничего не найдено."
    lines = [f"Результаты поиска по запросу «{query}»:"]
    for p in products:
        stock_str = f"в наличии: {p['stock']} шт." if p["stock"] > 0 else "нет в наличии"
        cat = f" | {p['category']}" if p.get("category") else ""
        lines.append(f"- [{p['id']}] {p['name']} | {p['price']} {p['currency']} | {stock_str}{cat}")
    return "\n".join(lines)


def get_product_details_as_text(payload: dict[str, Any]) -> str:
    """Format get_product_details structured payload as readable text."""
    if payload.get("error") == "not_found":
        return f"Товар #{payload['id']} не найден."
    if payload.get("error"):
        return "Ошибка при получении данных о товаре."
    stock_str = f"{payload['stock']} шт. в наличии" if payload["stock"] > 0 else "нет в наличии"
    return (
        f"Товар #{payload['id']}: {payload['name']}\n"
        f"  Бренд: {payload['brand'] or '—'} | Модель: {payload['model'] or '—'} | SKU: {payload['sku'] or '—'}\n"
        f"  Категория: {payload['category'] or '—'}\n"
        f"  Цена: {payload['price']} {payload['currency']}\n"
        f"  Остаток: {stock_str}\n"
        f"  Описание: {payload['description'] or 'Описание отсутствует'}"
    )


def check_stock_as_text(payload: dict[str, Any]) -> str:
    """Format check_stock structured payload as readable text."""
    if payload.get("error") == "not_found":
        return f"Товар #{payload['product_id']} не найден."
    if payload.get("error"):
        return "Ошибка при проверке остатков."
    name = payload.get("name", f"#{payload['product_id']}")
    pid = payload["product_id"]
    nodes = payload.get("nodes", [])
    supplier = payload.get("supplier_stock", 0)
    if not nodes:
        return (
            f"Товар «{name}» (#{pid}): остатки не зарегистрированы в системе. "
            f"На складе поставщика: {supplier} шт."
        )
    lines = [f"Остатки «{name}» (#{pid}) по узлам сети:"]
    for inv in nodes:
        lines.append(f"  - {inv['node']}: {inv['quantity']} шт.")
    lines.append(f"  Итого в сети: {payload.get('total', 0)} шт.")
    return "\n".join(lines)
