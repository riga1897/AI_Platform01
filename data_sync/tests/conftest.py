"""
Фикстуры для тестов data_sync.
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest

from network.models import Category, NetworkNode, Product


@pytest.fixture()
def factory_node(db) -> NetworkNode:
    """Узел сети типа FACTORY (корневой, без поставщика)."""
    return NetworkNode.objects.create(
        name="ТехноЗавод",
        node_type=NetworkNode.NodeType.FACTORY,
        email="factory@test.ru",
        country="Россия",
        city="Омск",
        street="ул. Заводская",
        house_number="1",
    )


@pytest.fixture()
def retail_node(db, factory_node) -> NetworkNode:
    """Узел сети типа RETAIL_NETWORK с поставщиком."""
    return NetworkNode.objects.create(
        name="ЭлектроМаркет",
        node_type=NetworkNode.NodeType.RETAIL_NETWORK,
        email="retail@test.ru",
        country="Россия",
        city="Омск",
        street="пр. Мира",
        house_number="10",
        supplier=factory_node,
    )


@pytest.fixture()
def category(db) -> Category:
    """Категория товаров."""
    return Category.objects.create(name="Смартфоны", slug="smartphones")


@pytest.fixture()
def product(db, factory_node, category) -> Product:
    """Товар, привязанный к factory_node и category."""
    return Product.objects.create(
        name="Тест Смартфон",
        model="TS-1",
        release_date="2024-01-01",
        network_node=factory_node,
        category=category,
        brand="TestBrand",
        sku="SKU-TS1-001",
        price="9990.00",
        currency="RUB",
        stock=10,
    )


@pytest.fixture()
def nodes_csv(tmp_path: Path, factory_node) -> Path:
    """Временный CSV-файл с узлами сети."""
    csv_path = tmp_path / "nodes.csv"
    csv_path.write_text(
        textwrap.dedent("""\
            name,node_type,email,country,city,street,house_number,debt,supplier_name
            НовыйЗавод,FACTORY,new@factory.ru,Россия,Москва,ул. Новая,5,0.00,
            НовыйМаркет,RETAIL_NETWORK,new@market.ru,Россия,Москва,ул. Старая,3,500.00,НовыйЗавод
        """),
        encoding="utf-8",
    )
    return csv_path


@pytest.fixture()
def nodes_json(tmp_path: Path) -> Path:
    """Временный JSON-файл с узлами сети."""
    data = [
        {
            "name": "JsonЗавод",
            "node_type": "FACTORY",
            "email": "json@factory.ru",
            "country": "Россия",
            "city": "Казань",
            "street": "ул. Кремлёвская",
            "house_number": "1",
            "debt": "0.00",
            "supplier_name": "",
        }
    ]
    p = tmp_path / "nodes.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


@pytest.fixture()
def nodes_xlsx(tmp_path: Path) -> Path:
    """Временный xlsx-файл с узлами сети."""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    headers = ["name", "node_type", "email", "country", "city", "street", "house_number", "debt", "supplier_name"]
    ws.append(headers)
    ws.append(["XlsxЗавод", "FACTORY", "xlsx@f.ru", "Россия", "Сочи", "ул. Морская", "2", "0", ""])
    p = tmp_path / "nodes.xlsx"
    wb.save(p)
    return p


@pytest.fixture()
def products_csv(tmp_path: Path, factory_node, category) -> Path:
    """Временный CSV-файл с товарами."""
    p = tmp_path / "products.csv"
    p.write_text(
        textwrap.dedent(f"""\
            name,model,release_date,network_node_name,category_name,description,brand,sku,price,currency,stock
            Новый Смарт,NS-100,2024-06-01,{factory_node.name},{category.name},Описание,TestBrand,SKU-NS-100,14990.00,RUB,5
        """),
        encoding="utf-8",
    )
    return p


@pytest.fixture()
def products_json(tmp_path: Path, factory_node) -> Path:
    """Временный JSON-файл с товарами."""
    data = [
        {
            "name": "Json Ноутбук",
            "model": "JN-200",
            "release_date": "2024-01-15",
            "network_node_name": factory_node.name,
            "category_name": "",
            "description": "",
            "brand": "JsonBrand",
            "sku": "SKU-JN-200",
            "price": "49990.00",
            "currency": "RUB",
            "stock": "3",
        }
    ]
    p = tmp_path / "products.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p
