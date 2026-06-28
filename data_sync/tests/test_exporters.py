"""
Тесты экспортёров NetworkNodeExporter и ProductExporter.

Также тестирует базовый класс BaseExporter.
"""

from __future__ import annotations

import csv
import json

import pytest

from data_sync.exporters.network_nodes import NetworkNodeExporter
from data_sync.exporters.products import ProductExporter
from network.models import Category, NetworkNode, Product

# ---------------------------------------------------------------------------
# Фикстуры
# ---------------------------------------------------------------------------


@pytest.fixture()
def factory_node(db) -> NetworkNode:
    return NetworkNode.objects.create(
        name="ЭкспортЗавод",
        node_type=NetworkNode.NodeType.FACTORY,
        email="exp@factory.ru",
        country="Россия",
        city="Пермь",
        street="ул. Экспортная",
        house_number="10",
        debt="0.00",
    )


@pytest.fixture()
def retail_node(db, factory_node) -> NetworkNode:
    return NetworkNode.objects.create(
        name="ЭкспортМаркет",
        node_type=NetworkNode.NodeType.RETAIL_NETWORK,
        email="exp@market.ru",
        country="Россия",
        city="Пермь",
        street="ул. Торговая",
        house_number="5",
        debt="150.50",
        supplier=factory_node,
    )


@pytest.fixture()
def category(db) -> Category:
    return Category.objects.create(name="Планшеты", slug="tablets")


@pytest.fixture()
def product(db, factory_node, category) -> Product:
    return Product.objects.create(
        name="Планшет Pro",
        model="PP-500",
        release_date="2024-05-01",
        network_node=factory_node,
        category=category,
        brand="ProBrand",
        sku="SKU-PP-500",
        price="32990.00",
        currency="RUB",
        stock=15,
    )


@pytest.fixture()
def product_no_sku(db, factory_node) -> Product:
    return Product.objects.create(
        name="Безымянный Планшет",
        model="BP-999",
        release_date="2023-01-01",
        network_node=factory_node,
        price="10000.00",
    )


# ---------------------------------------------------------------------------
# NetworkNodeExporter
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestNetworkNodeExporter:
    def test_field_names(self):
        exp = NetworkNodeExporter()
        assert "name" in exp.field_names
        assert "supplier_name" in exp.field_names
        assert "hierarchy_level" in exp.field_names

    def test_export_csv(self, factory_node, retail_node, tmp_path):
        exp = NetworkNodeExporter()
        out = tmp_path / "nodes.csv"
        count = exp.export_to(out, "csv")
        assert count == 2
        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        names = [r["name"] for r in rows]
        assert "ЭкспортЗавод" in names
        assert "ЭкспортМаркет" in names

    def test_supplier_name_empty_for_root(self, factory_node, tmp_path):
        exp = NetworkNodeExporter()
        out = tmp_path / "nodes.csv"
        exp.export_to(out, "csv")
        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        root = next(r for r in rows if r["name"] == "ЭкспортЗавод")
        assert root["supplier_name"] == ""

    def test_supplier_name_for_child(self, factory_node, retail_node, tmp_path):
        exp = NetworkNodeExporter()
        out = tmp_path / "nodes.csv"
        exp.export_to(out, "csv")
        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        child = next(r for r in rows if r["name"] == "ЭкспортМаркет")
        assert child["supplier_name"] == "ЭкспортЗавод"

    def test_export_json(self, factory_node, tmp_path):
        exp = NetworkNodeExporter()
        out = tmp_path / "nodes.json"
        count = exp.export_to(out, "json")
        assert count == 1
        data = json.loads(out.read_text(encoding="utf-8"))
        assert isinstance(data, list)
        assert data[0]["name"] == "ЭкспортЗавод"

    def test_creates_parent_directories(self, factory_node, tmp_path):
        exp = NetworkNodeExporter()
        out = tmp_path / "deep" / "dir" / "nodes.csv"
        exp.export_to(out, "csv")
        assert out.exists()

    def test_unsupported_format_raises(self, factory_node, tmp_path):
        exp = NetworkNodeExporter()
        out = tmp_path / "nodes.xml"
        with pytest.raises(ValueError, match="Неподдерживаемый формат"):
            exp.export_to(out, "xml")

    def test_empty_database(self, db, tmp_path):
        exp = NetworkNodeExporter()
        out = tmp_path / "empty.csv"
        count = exp.export_to(out, "csv")
        assert count == 0


# ---------------------------------------------------------------------------
# ProductExporter
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestProductExporter:
    def test_field_names(self):
        exp = ProductExporter()
        assert "name" in exp.field_names
        assert "sku" in exp.field_names
        assert "network_node_name" in exp.field_names

    def test_export_csv(self, product, tmp_path):
        exp = ProductExporter()
        out = tmp_path / "products.csv"
        count = exp.export_to(out, "csv")
        assert count == 1
        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        assert rows[0]["name"] == "Планшет Pro"
        assert rows[0]["sku"] == "SKU-PP-500"
        assert rows[0]["category_name"] == "Планшеты"

    def test_export_json(self, product, tmp_path):
        exp = ProductExporter()
        out = tmp_path / "products.json"
        count = exp.export_to(out, "json")
        assert count == 1

    def test_filter_by_node_id(self, product, product_no_sku, factory_node, tmp_path):
        exp = ProductExporter()
        out = tmp_path / "filtered.csv"
        count = exp.export_to(out, "csv", node_id=factory_node.pk)
        assert count == 2

    def test_no_category_exports_empty_string(self, product_no_sku, tmp_path):
        exp = ProductExporter()
        out = tmp_path / "products.csv"
        exp.export_to(out, "csv")
        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        no_cat = next(r for r in rows if r["name"] == "Безымянный Планшет")
        assert no_cat["category_name"] == ""

    def test_no_sku_exports_empty_string(self, product_no_sku, tmp_path):
        exp = ProductExporter()
        out = tmp_path / "products.csv"
        exp.export_to(out, "csv")
        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        row = next(r for r in rows if r["name"] == "Безымянный Планшет")
        assert row["sku"] == ""


# ---------------------------------------------------------------------------
# Xlsx-экспорт (#203)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestNetworkNodeExporterXlsx:
    """Тесты xlsx-экспорта NetworkNodeExporter."""

    def test_xlsx_in_supported_formats(self):
        """BaseExporter.SUPPORTED_FORMATS содержит 'xlsx'."""
        from data_sync.exporters.base import BaseExporter

        assert "xlsx" in BaseExporter.SUPPORTED_FORMATS

    def test_export_xlsx_creates_file(self, factory_node, retail_node, tmp_path):
        """export_to(path, 'xlsx') создаёт файл и возвращает правильное кол-во записей."""
        exp = NetworkNodeExporter()
        out = tmp_path / "nodes.xlsx"
        count = exp.export_to(out, "xlsx")
        assert count == 2
        assert out.exists()

    def test_export_xlsx_has_correct_headers(self, factory_node, tmp_path):
        """Первая строка xlsx-файла совпадает с field_names экспортёра."""
        import openpyxl

        exp = NetworkNodeExporter()
        out = tmp_path / "nodes_hdr.xlsx"
        exp.export_to(out, "xlsx")
        wb = openpyxl.load_workbook(out)
        ws = wb.active
        headers = [ws.cell(1, i + 1).value for i in range(len(exp.field_names))]
        assert headers == exp.field_names

    def test_export_xlsx_has_correct_data(self, factory_node, retail_node, tmp_path):
        """Данные в xlsx-файле соответствуют записям в БД."""
        import openpyxl

        exp = NetworkNodeExporter()
        out = tmp_path / "nodes_data.xlsx"
        exp.export_to(out, "xlsx")
        wb = openpyxl.load_workbook(out)
        ws = wb.active
        name_col = exp.field_names.index("name") + 1
        names = [ws.cell(row, name_col).value for row in range(2, ws.max_row + 1)]
        assert "ЭкспортЗавод" in names
        assert "ЭкспортМаркет" in names

    def test_export_xlsx_unsupported_format_still_raises(self, factory_node, tmp_path):
        """Неизвестный формат по-прежнему бросает ValueError."""
        exp = NetworkNodeExporter()
        out = tmp_path / "nodes.xml"
        with pytest.raises(ValueError, match="Неподдерживаемый формат"):
            exp.export_to(out, "xml")


@pytest.mark.django_db
class TestProductExporterXlsx:
    """Тесты xlsx-экспорта ProductExporter."""

    def test_export_xlsx_creates_file(self, product, tmp_path):
        """export_to(path, 'xlsx') создаёт файл и возвращает кол-во записей."""
        exp = ProductExporter()
        out = tmp_path / "products.xlsx"
        count = exp.export_to(out, "xlsx")
        assert count == 1
        assert out.exists()

    def test_export_xlsx_has_correct_data(self, product, tmp_path):
        """Данные в xlsx-файле соответствуют записям в БД."""
        import openpyxl

        exp = ProductExporter()
        out = tmp_path / "products_data.xlsx"
        exp.export_to(out, "xlsx")
        wb = openpyxl.load_workbook(out)
        ws = wb.active
        name_col = exp.field_names.index("name") + 1
        assert ws.cell(2, name_col).value == "Планшет Pro"

    def test_export_xlsx_has_correct_headers(self, product, tmp_path):
        """Первая строка xlsx-файла соответствует field_names ProductExporter."""
        import openpyxl

        exp = ProductExporter()
        out = tmp_path / "products_hdr.xlsx"
        exp.export_to(out, "xlsx")
        wb = openpyxl.load_workbook(out)
        ws = wb.active
        headers = [ws.cell(1, i + 1).value for i in range(len(exp.field_names))]
        assert headers == exp.field_names


# ---------------------------------------------------------------------------
# BaseExporter._write_xlsx — unit tests with a minimal stub (#344)
# ---------------------------------------------------------------------------


class _StubExporter:
    """Минимальная конкретная реализация BaseExporter для тестирования _write_xlsx."""

    field_names = ["id", "title", "value"]

    def _write_xlsx(self, path, rows):
        from data_sync.exporters.base import BaseExporter

        BaseExporter._write_xlsx(self, path, rows)  # type: ignore[arg-type]


class TestBaseExporterWriteXlsx:
    """Unit-тесты BaseExporter._write_xlsx через минимальный stub-экспортёр."""

    def _make_xlsx(self, tmp_path, rows):
        exporter = _StubExporter()
        path = tmp_path / "stub.xlsx"
        exporter._write_xlsx(path, rows)
        return path

    def test_file_is_valid_xlsx(self, tmp_path):
        """openpyxl может открыть созданный файл без ошибок."""
        import openpyxl

        path = self._make_xlsx(tmp_path, [{"id": "1", "title": "T", "value": "V"}])
        wb = openpyxl.load_workbook(path)
        assert wb is not None

    def test_headers_written_as_first_row(self, tmp_path):
        """Первая строка xlsx содержит field_names в правильном порядке."""
        import openpyxl

        path = self._make_xlsx(tmp_path, [{"id": "1", "title": "T", "value": "V"}])
        ws = openpyxl.load_workbook(path).active
        headers = [ws.cell(1, col + 1).value for col in range(len(_StubExporter.field_names))]
        assert headers == _StubExporter.field_names

    def test_all_field_values_written(self, tmp_path):
        """Значения всех полей записываются в соответствующие ячейки."""
        import openpyxl

        rows = [
            {"id": "10", "title": "Alpha", "value": "100"},
            {"id": "20", "title": "Beta", "value": "200"},
        ]
        path = self._make_xlsx(tmp_path, rows)
        ws = openpyxl.load_workbook(path).active

        id_col = _StubExporter.field_names.index("id") + 1
        title_col = _StubExporter.field_names.index("title") + 1
        value_col = _StubExporter.field_names.index("value") + 1

        assert ws.cell(2, id_col).value == "10"
        assert ws.cell(2, title_col).value == "Alpha"
        assert ws.cell(2, value_col).value == "100"
        assert ws.cell(3, id_col).value == "20"
        assert ws.cell(3, title_col).value == "Beta"
        assert ws.cell(3, value_col).value == "200"

    def test_none_values_converted_to_empty_string(self, tmp_path):
        """None в данных не сохраняется как реальное значение в xlsx-ячейке.

        openpyxl нормализует пустую строку обратно в None при чтении, поэтому
        мы проверяем, что ячейка не содержит содержательного значения (None или '').
        """
        import openpyxl

        rows = [{"id": "1", "title": None, "value": None}]
        path = self._make_xlsx(tmp_path, rows)
        ws = openpyxl.load_workbook(path).active

        title_col = _StubExporter.field_names.index("title") + 1
        value_col = _StubExporter.field_names.index("value") + 1

        assert ws.cell(2, title_col).value in (None, "")
        assert ws.cell(2, value_col).value in (None, "")

    def test_missing_keys_treated_as_none(self, tmp_path):
        """Если ключ отсутствует в словаре строки, ячейка не содержит значения.

        openpyxl нормализует пустую строку в None при чтении.
        """
        import openpyxl

        rows = [{"id": "5"}]
        path = self._make_xlsx(tmp_path, rows)
        ws = openpyxl.load_workbook(path).active

        title_col = _StubExporter.field_names.index("title") + 1
        assert ws.cell(2, title_col).value in (None, "")

    def test_empty_rows_produces_only_header(self, tmp_path):
        """При пустом списке строк xlsx содержит только заголовок (1 строка)."""
        import openpyxl

        path = self._make_xlsx(tmp_path, [])
        ws = openpyxl.load_workbook(path).active
        assert ws.max_row == 1
