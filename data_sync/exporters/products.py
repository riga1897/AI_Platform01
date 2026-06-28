"""
Экспортёр товаров (Product) в CSV / JSON.

Поддерживает фильтрацию по node_id (--node-id в management-команде).
"""

from __future__ import annotations

from typing import Any

from network.models import Product

from .base import BaseExporter


class ProductExporter(BaseExporter):
    """Экспортирует Product в CSV или JSON."""

    @property
    def field_names(self) -> list[str]:
        return [
            "name",
            "model",
            "release_date",
            "network_node_name",
            "category_name",
            "description",
            "brand",
            "sku",
            "price",
            "currency",
            "stock",
        ]

    def get_rows(self, **filters: Any) -> list[dict[str, Any]]:
        qs = Product.objects.select_related("network_node", "category").order_by("name")
        node_id = filters.get("node_id")
        if node_id is not None:
            qs = qs.filter(network_node_id=node_id)
        rows = []
        for product in qs:
            rows.append(
                {
                    "name": product.name,
                    "model": product.model,
                    "release_date": str(product.release_date),
                    "network_node_name": product.network_node.name,
                    "category_name": product.category.name if product.category else "",
                    "description": product.description,
                    "brand": product.brand,
                    "sku": product.sku or "",
                    "price": str(product.price),
                    "currency": product.currency,
                    "stock": product.stock,
                }
            )
        return rows
