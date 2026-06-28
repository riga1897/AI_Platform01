"""
Импортёр узлов сети (NetworkNode) из CSV / JSON / xlsx.

Поддерживает разрешение FK поставщика по имени (supplier_name).
Ключ upsert — поле name (уникальное имя узла).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from network.models import NetworkNode

from .base import BaseImporter


class NetworkNodeImporter(BaseImporter):
    """
    Импортёр NetworkNode.

    Обязательные колонки: name, node_type, email, country, city,
                          street, house_number.
    Опциональные: debt, supplier_name.
    """

    REQUIRED_FIELDS = [
        "name",
        "node_type",
        "email",
        "country",
        "city",
        "street",
        "house_number",
    ]

    def _resolve_supplier(self, supplier_name: str) -> NetworkNode | None:
        name = (supplier_name or "").strip()
        if not name:
            return None
        try:
            return NetworkNode.objects.get(name=name)
        except NetworkNode.DoesNotExist as err:
            raise ValueError(f"Поставщик «{name}» не найден в БД") from err

    def _parse_debt(self, raw: str) -> Decimal:
        try:
            return Decimal(str(raw or "0").strip() or "0")
        except InvalidOperation as err:
            raise ValueError(f"Некорректное значение задолженности: {raw!r}") from err

    def _row_to_kwargs(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "node_type": row["node_type"].strip().upper(),
            "email": row["email"].strip(),
            "country": row["country"].strip(),
            "city": row["city"].strip(),
            "street": row["street"].strip(),
            "house_number": row["house_number"].strip(),
            "debt": self._parse_debt(row.get("debt", "0")),
            "supplier": self._resolve_supplier(row.get("supplier_name", "")),
        }

    def _insert(self, row: dict[str, Any]) -> bool:
        name = row["name"].strip()
        if NetworkNode.objects.filter(name=name).exists():
            return False
        kwargs = self._row_to_kwargs(row)
        NetworkNode(name=name, **kwargs).save()
        return True

    def _upsert(self, row: dict[str, Any]) -> bool:
        name = row["name"].strip()
        kwargs = self._row_to_kwargs(row)
        try:
            obj = NetworkNode.objects.get(name=name)
            for key, value in kwargs.items():
                setattr(obj, key, value)
            obj.save()
            return False
        except NetworkNode.DoesNotExist:
            NetworkNode(name=name, **kwargs).save()
            return True

    def _delete_all(self) -> None:
        NetworkNode.objects.update(supplier=None)
        NetworkNode.objects.all().delete()
