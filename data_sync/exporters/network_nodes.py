"""
Экспортёр узлов сети (NetworkNode) в CSV / JSON.
"""

from __future__ import annotations

from typing import Any

from network.models import NetworkNode

from .base import BaseExporter


class NetworkNodeExporter(BaseExporter):
    """Экспортирует NetworkNode в CSV или JSON."""

    @property
    def field_names(self) -> list[str]:
        return [
            "name",
            "node_type",
            "email",
            "country",
            "city",
            "street",
            "house_number",
            "debt",
            "supplier_name",
            "hierarchy_level",
        ]

    def get_rows(self, **filters: Any) -> list[dict[str, Any]]:
        qs = NetworkNode.objects.select_related("supplier").order_by("hierarchy_level", "name")
        rows = []
        for node in qs:
            rows.append(
                {
                    "name": node.name,
                    "node_type": node.node_type,
                    "email": node.email,
                    "country": node.country,
                    "city": node.city,
                    "street": node.street,
                    "house_number": node.house_number,
                    "debt": str(node.debt),
                    "supplier_name": node.supplier.name if node.supplier else "",
                    "hierarchy_level": node.hierarchy_level,
                }
            )
        return rows
