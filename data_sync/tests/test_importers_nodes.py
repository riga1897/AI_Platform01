"""
Тесты NetworkNodeImporter.
"""

from __future__ import annotations

import textwrap
from decimal import Decimal
from pathlib import Path

import pytest

from data_sync.importers.network_nodes import NetworkNodeImporter
from network.models import NetworkNode

# ---------------------------------------------------------------------------
# Фикстуры
# ---------------------------------------------------------------------------


@pytest.fixture()
def factory(db) -> NetworkNode:
    return NetworkNode.objects.create(
        name="ПервичныйЗавод",
        node_type=NetworkNode.NodeType.FACTORY,
        email="primary@factory.ru",
        country="Россия",
        city="Самара",
        street="ул. Промышленная",
        house_number="1",
    )


@pytest.fixture()
def simple_csv(tmp_path: Path) -> Path:
    p = tmp_path / "nodes.csv"
    p.write_text(
        textwrap.dedent("""\
            name,node_type,email,country,city,street,house_number,debt,supplier_name
            ЗаводА,FACTORY,a@factory.ru,Россия,Уфа,ул. А,1,0.00,
            МаркетБ,RETAIL_NETWORK,b@market.ru,Россия,Уфа,ул. Б,2,100.00,ЗаводА
        """),
        encoding="utf-8",
    )
    return p


@pytest.fixture()
def update_csv(tmp_path: Path) -> Path:
    p = tmp_path / "nodes_update.csv"
    p.write_text(
        textwrap.dedent("""\
            name,node_type,email,country,city,street,house_number,debt,supplier_name
            ПервичныйЗавод,FACTORY,updated@factory.ru,Россия,Самара,ул. Новая,99,250.00,
        """),
        encoding="utf-8",
    )
    return p


# ---------------------------------------------------------------------------
# insert_only
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestNetworkNodeInsertOnly:
    def test_inserts_factory_without_supplier(self, tmp_path):
        p = tmp_path / "f.csv"
        p.write_text(
            "name,node_type,email,country,city,street,house_number,debt,supplier_name\n"
            "НовыйЗавод,FACTORY,new@factory.ru,Россия,Москва,ул. Тест,1,0,\n",
            encoding="utf-8",
        )
        imp = NetworkNodeImporter()
        result = imp.import_file(p, "csv", "insert_only")
        assert result.created == 1
        assert NetworkNode.objects.filter(name="НовыйЗавод").exists()

    def test_inserts_chain_two_rows(self, simple_csv):
        imp = NetworkNodeImporter()
        result = imp.import_file(simple_csv, "csv", "insert_only")
        assert result.created == 2
        assert NetworkNode.objects.count() == 2

    def test_skips_existing(self, factory, tmp_path):
        p = tmp_path / "exists.csv"
        p.write_text(
            "name,node_type,email,country,city,street,house_number,debt,supplier_name\n"
            f"{factory.name},FACTORY,x@y.ru,Россия,Самара,ул. X,1,0,\n",
            encoding="utf-8",
        )
        imp = NetworkNodeImporter()
        result = imp.import_file(p, "csv", "insert_only")
        assert result.created == 0

    def test_error_when_supplier_not_found(self, tmp_path):
        p = tmp_path / "bad.csv"
        p.write_text(
            "name,node_type,email,country,city,street,house_number,debt,supplier_name\n"
            "МаркетX,RETAIL_NETWORK,x@m.ru,Россия,Краснодар,ул. 1,1,0,НесуществующийПоставщик\n",
            encoding="utf-8",
        )
        imp = NetworkNodeImporter()
        result = imp.import_file(p, "csv", "insert_only")
        assert result.failed == 1
        assert result.errors

    def test_error_invalid_debt(self, tmp_path):
        p = tmp_path / "bad_debt.csv"
        p.write_text(
            "name,node_type,email,country,city,street,house_number,debt,supplier_name\n"
            "ЗаводZ,FACTORY,z@f.ru,Россия,Волга,ул. Z,1,not_a_number,\n",
            encoding="utf-8",
        )
        imp = NetworkNodeImporter()
        result = imp.import_file(p, "csv", "insert_only")
        assert result.failed == 1


# ---------------------------------------------------------------------------
# upsert
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestNetworkNodeUpsert:
    def test_creates_new(self, simple_csv):
        imp = NetworkNodeImporter()
        result = imp.import_file(simple_csv, "csv", "upsert")
        assert result.created == 2
        assert result.updated == 0

    def test_updates_existing(self, factory, update_csv):
        imp = NetworkNodeImporter()
        result = imp.import_file(update_csv, "csv", "upsert")
        assert result.updated == 1
        factory.refresh_from_db()
        assert factory.email == "updated@factory.ru"
        assert factory.debt == Decimal("250.00")

    def test_resolve_supplier_in_upsert(self, simple_csv):
        imp = NetworkNodeImporter()
        imp.import_file(simple_csv, "csv", "upsert")
        market = NetworkNode.objects.get(name="МаркетБ")
        assert market.supplier is not None
        assert market.supplier.name == "ЗаводА"


# ---------------------------------------------------------------------------
# replace
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestNetworkNodeReplace:
    def test_deletes_old_and_inserts_new(self, factory, simple_csv):
        imp = NetworkNodeImporter()
        result = imp.import_file(simple_csv, "csv", "replace")
        assert result.created == 2
        assert not NetworkNode.objects.filter(name=factory.name).exists()


# ---------------------------------------------------------------------------
# _parse_debt (прямые вызовы)
# ---------------------------------------------------------------------------


class TestParseDebt:
    def test_zero_string(self):
        imp = NetworkNodeImporter()
        assert imp._parse_debt("0") == Decimal("0")

    def test_empty_string_defaults_to_zero(self):
        imp = NetworkNodeImporter()
        assert imp._parse_debt("") == Decimal("0")

    def test_valid_decimal(self):
        imp = NetworkNodeImporter()
        assert imp._parse_debt("1234.56") == Decimal("1234.56")

    def test_invalid_raises(self):
        imp = NetworkNodeImporter()
        with pytest.raises(ValueError, match="Некорректное значение задолженности"):
            imp._parse_debt("abc")
