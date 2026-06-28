"""
Тесты ProductImporter.
"""

from __future__ import annotations

import json
import textwrap
from decimal import Decimal
from pathlib import Path

import pytest

from data_sync.importers.products import ProductImporter
from network.models import Category, NetworkNode, Product

# ---------------------------------------------------------------------------
# Фикстуры
# ---------------------------------------------------------------------------


@pytest.fixture()
def node(db) -> NetworkNode:
    return NetworkNode.objects.create(
        name="ТестовыйУзел",
        node_type=NetworkNode.NodeType.FACTORY,
        email="node@test.ru",
        country="Россия",
        city="Тест",
        street="ул. Тест",
        house_number="1",
    )


@pytest.fixture()
def cat(db) -> Category:
    return Category.objects.create(name="Ноутбуки", slug="laptops")


def _csv(tmp_path: Path, node_name: str, cat_name: str = "") -> Path:
    p = tmp_path / "products.csv"
    p.write_text(
        textwrap.dedent(f"""\
            name,model,release_date,network_node_name,category_name,description,brand,sku,price,currency,stock
            LapTop Pro,LP-100,2024-03-15,{node_name},{cat_name},Описание,BrandX,SKU-LP-100,59990.00,RUB,7
        """),
        encoding="utf-8",
    )
    return p


# ---------------------------------------------------------------------------
# insert_only
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestProductInsertOnly:
    def test_inserts_product(self, node, cat, tmp_path):
        p = _csv(tmp_path, node.name, cat.name)
        imp = ProductImporter()
        result = imp.import_file(p, "csv", "insert_only")
        assert result.created == 1
        assert Product.objects.filter(name="LapTop Pro").exists()

    def test_inserts_without_category(self, node, tmp_path):
        p = _csv(tmp_path, node.name)
        imp = ProductImporter()
        result = imp.import_file(p, "csv", "insert_only")
        assert result.created == 1
        prod = Product.objects.get(name="LapTop Pro")
        assert prod.category is None

    def test_skips_existing_by_sku(self, node, cat, tmp_path):
        Product.objects.create(
            name="LapTop Pro",
            model="LP-100",
            release_date="2024-03-15",
            network_node=node,
            sku="SKU-LP-100",
            price="59990",
        )
        p = _csv(tmp_path, node.name, cat.name)
        imp = ProductImporter()
        result = imp.import_file(p, "csv", "insert_only")
        assert result.created == 0

    def test_skips_existing_by_name_model(self, node, tmp_path):
        """Если CSV не содержит SKU и продукт уже есть в БД по name+model — пропустить."""
        import textwrap

        p = tmp_path / "no_sku.csv"
        p.write_text(
            textwrap.dedent(f"""\
                name,model,release_date,network_node_name,category_name,description,brand,sku,price,currency,stock
                LapTop Pro,LP-100,2024-03-15,{node.name},,Без SKU,Brand,,59990.00,RUB,1
            """),
            encoding="utf-8",
        )
        Product.objects.create(
            name="LapTop Pro",
            model="LP-100",
            release_date="2024-03-15",
            network_node=node,
            price="59990",
        )
        imp = ProductImporter()
        result = imp.import_file(p, "csv", "insert_only")
        assert result.created == 0

    def test_error_when_node_not_found(self, tmp_path):
        p = _csv(tmp_path, "НесуществующийУзел")
        imp = ProductImporter()
        result = imp.import_file(p, "csv", "insert_only")
        assert result.failed == 1

    def test_error_when_category_not_found(self, node, tmp_path):
        p = _csv(tmp_path, node.name, "НесуществующаяКатегория")
        imp = ProductImporter()
        result = imp.import_file(p, "csv", "insert_only")
        assert result.failed == 1

    def test_json_format(self, node, tmp_path):
        data = [
            {
                "name": "Json Продукт",
                "model": "JP-1",
                "release_date": "2024-01-01",
                "network_node_name": node.name,
                "category_name": "",
                "description": "",
                "brand": "JB",
                "sku": "SKU-JP-1",
                "price": "1000",
                "currency": "RUB",
                "stock": "2",
            }
        ]
        p = tmp_path / "products.json"
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        imp = ProductImporter()
        result = imp.import_file(p, "json", "insert_only")
        assert result.created == 1


# ---------------------------------------------------------------------------
# upsert
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestProductUpsert:
    def test_creates_new(self, node, cat, tmp_path):
        p = _csv(tmp_path, node.name, cat.name)
        imp = ProductImporter()
        result = imp.import_file(p, "csv", "upsert")
        assert result.created == 1

    def test_updates_existing_by_sku(self, node, cat, tmp_path):
        Product.objects.create(
            name="Old Name",
            model="LP-100",
            release_date="2024-01-01",
            network_node=node,
            sku="SKU-LP-100",
            price="1000",
        )
        p = _csv(tmp_path, node.name, cat.name)
        imp = ProductImporter()
        result = imp.import_file(p, "csv", "upsert")
        assert result.updated == 1
        prod = Product.objects.get(sku="SKU-LP-100")
        assert prod.name == "LapTop Pro"

    def test_updates_existing_by_name_model(self, node, tmp_path):
        """Если CSV не содержит SKU — поиск по name+model, обновляем существующую запись."""
        import textwrap

        p = tmp_path / "no_sku.csv"
        p.write_text(
            textwrap.dedent(f"""\
                name,model,release_date,network_node_name,category_name,description,brand,sku,price,currency,stock
                LapTop Pro,LP-100,2024-03-15,{node.name},,Обновлено,BrandX,,14990.00,RUB,5
            """),
            encoding="utf-8",
        )
        Product.objects.create(
            name="LapTop Pro",
            model="LP-100",
            release_date="2024-01-01",
            network_node=node,
            price="1000",
        )
        imp = ProductImporter()
        result = imp.import_file(p, "csv", "upsert")
        assert result.updated == 1


# ---------------------------------------------------------------------------
# replace
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestProductReplace:
    def test_deletes_old_and_inserts_new(self, node, cat, tmp_path):
        old = Product.objects.create(
            name="StariyTovar",
            model="ST-0",
            release_date="2020-01-01",
            network_node=node,
            price="100",
        )
        p = _csv(tmp_path, node.name, cat.name)
        imp = ProductImporter()
        result = imp.import_file(p, "csv", "replace")
        assert result.created == 1
        assert not Product.objects.filter(pk=old.pk).exists()


# ---------------------------------------------------------------------------
# Парсинг дат
# ---------------------------------------------------------------------------


class TestParseDate:
    def test_iso_format(self):
        imp = ProductImporter()
        from datetime import date

        assert imp._parse_date("2024-06-15") == date(2024, 6, 15)

    def test_dot_format(self):
        imp = ProductImporter()
        from datetime import date

        assert imp._parse_date("15.06.2024") == date(2024, 6, 15)

    def test_slash_format(self):
        imp = ProductImporter()
        from datetime import date

        assert imp._parse_date("15/06/2024") == date(2024, 6, 15)

    def test_invalid_raises(self):
        imp = ProductImporter()
        with pytest.raises(ValueError, match="Некорректная дата"):
            imp._parse_date("not-a-date")


# ---------------------------------------------------------------------------
# Парсинг Decimal
# ---------------------------------------------------------------------------


class TestParseDecimal:
    def test_valid(self):
        imp = ProductImporter()
        assert imp._parse_decimal("1234.56") == Decimal("1234.56")

    def test_empty_uses_default(self):
        imp = ProductImporter()
        assert imp._parse_decimal("") == Decimal("0.00")

    def test_invalid_raises(self):
        imp = ProductImporter()
        with pytest.raises(ValueError, match="Некорректное числовое значение"):
            imp._parse_decimal("xyz")
