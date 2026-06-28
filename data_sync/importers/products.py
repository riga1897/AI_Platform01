"""
Импортёр товаров (Product) из CSV / JSON / xlsx.

FK: network_node — по имени (network_node_name).
FK: category    — по имени (category_name), необязательно.
Ключ upsert     — sku (если задан), иначе name + model.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from network.models import Category, NetworkNode, Product

from .base import BaseImporter


class ProductImporter(BaseImporter):
    """
    Импортёр Product.

    Обязательные колонки: name, model, release_date, network_node_name.
    Опциональные: category_name, description, brand, sku, price, currency, stock.
    """

    REQUIRED_FIELDS = ["name", "model", "release_date", "network_node_name"]

    def _resolve_node(self, name: str) -> NetworkNode:
        try:
            return NetworkNode.objects.get(name=name.strip())
        except NetworkNode.DoesNotExist as err:
            raise ValueError(f"Узел сети «{name}» не найден в БД") from err

    def _resolve_category(self, name: str) -> Category | None:
        name = (name or "").strip()
        if not name:
            return None
        try:
            return Category.objects.get(name=name)
        except Category.DoesNotExist as err:
            raise ValueError(f"Категория «{name}» не найдена в БД") from err

    def _parse_date(self, raw: str) -> date:
        raw = (raw or "").strip()
        for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
            try:
                return date.fromisoformat(raw) if fmt == "%Y-%m-%d" else _strpdate(raw, fmt)
            except (ValueError, AttributeError):
                continue
        raise ValueError(f"Некорректная дата: {raw!r} (ожидается YYYY-MM-DD)")

    def _parse_decimal(self, raw: str, default: str = "0.00") -> Decimal:
        try:
            return Decimal(str(raw or default).strip() or default)
        except InvalidOperation as err:
            raise ValueError(f"Некорректное числовое значение: {raw!r}") from err

    def _row_to_kwargs(self, row: dict[str, Any]) -> dict[str, Any]:
        sku_raw = (row.get("sku") or "").strip() or None
        return {
            "model": row["model"].strip(),
            "release_date": self._parse_date(row["release_date"]),
            "network_node": self._resolve_node(row["network_node_name"]),
            "category": self._resolve_category(row.get("category_name", "")),
            "description": (row.get("description") or "").strip(),
            "brand": (row.get("brand") or "").strip(),
            "sku": sku_raw,
            "price": self._parse_decimal(row.get("price", "0")),
            "currency": (row.get("currency") or Product.Currency.RUB).strip().upper(),
            "stock": int(row.get("stock") or 0),
        }

    def _lookup_existing(self, row: dict[str, Any]) -> Product | None:
        sku = (row.get("sku") or "").strip()
        if sku:
            return Product.objects.filter(sku=sku).first()
        return Product.objects.filter(
            name=row["name"].strip(),
            model=row["model"].strip(),
        ).first()

    def _insert(self, row: dict[str, Any]) -> bool:
        existing = self._lookup_existing(row)
        if existing is not None:
            return False
        kwargs = self._row_to_kwargs(row)
        Product.objects.create(name=row["name"].strip(), **kwargs)
        return True

    def _upsert(self, row: dict[str, Any]) -> bool:
        kwargs = self._row_to_kwargs(row)
        existing = self._lookup_existing(row)
        if existing is not None:
            for key, value in kwargs.items():
                setattr(existing, key, value)
            existing.name = row["name"].strip()
            existing.save()
            return False
        Product.objects.create(name=row["name"].strip(), **kwargs)
        return True

    def _delete_all(self) -> None:
        Product.objects.all().delete()


def _strpdate(value: str, fmt: str) -> date:
    from datetime import datetime

    return datetime.strptime(value, fmt).date()
