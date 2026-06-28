"""
Тесты базового класса BaseImporter.

Использует минимальный конкретный имплементатор для изоляции поведения.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from data_sync.importers.base import BaseImporter, ImportResult

# ---------------------------------------------------------------------------
# Конкретный имплементатор для тестов
# ---------------------------------------------------------------------------


class _StubImporter(BaseImporter):
    """Минимальный конкретный имплементатор: хранит строки в памяти."""

    REQUIRED_FIELDS = ["name", "value"]

    def __init__(self):
        self.store: list[dict] = []

    def _insert(self, row: dict[str, Any]) -> bool:
        exists = any(r["name"] == row["name"] for r in self.store)
        if exists:
            return False
        self.store.append(dict(row))
        return True

    def _upsert(self, row: dict[str, Any]) -> bool:
        for i, r in enumerate(self.store):
            if r["name"] == row["name"]:
                self.store[i] = dict(row)
                return False
        self.store.append(dict(row))
        return True

    def _delete_all(self) -> None:
        self.store.clear()


class _RaisingImporter(_StubImporter):
    """Имплементатор, который всегда бросает исключение в _insert/_upsert."""

    def _insert(self, row: dict[str, Any]) -> bool:
        raise ValueError("обязательная ошибка")

    def _upsert(self, row: dict[str, Any]) -> bool:
        raise ValueError("обязательная ошибка")

    def _delete_all(self) -> None:
        pass


# ---------------------------------------------------------------------------
# Вспомогательные фикстуры
# ---------------------------------------------------------------------------


@pytest.fixture()
def valid_csv(tmp_path: Path) -> Path:
    p = tmp_path / "data.csv"
    p.write_text("name,value\nalpha,1\nbeta,2\n", encoding="utf-8")
    return p


@pytest.fixture()
def valid_json(tmp_path: Path) -> Path:
    data = [{"name": "alpha", "value": "1"}, {"name": "beta", "value": "2"}]
    p = tmp_path / "data.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


@pytest.fixture()
def valid_xlsx(tmp_path: Path) -> Path:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["name", "value"])
    ws.append(["alpha", "1"])
    ws.append(["beta", "2"])
    p = tmp_path / "data.xlsx"
    wb.save(p)
    return p


@pytest.fixture()
def missing_field_csv(tmp_path: Path) -> Path:
    p = tmp_path / "bad.csv"
    p.write_text("name\nalpha\n", encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Тесты ImportResult
# ---------------------------------------------------------------------------


class TestImportResult:
    def test_default_values(self):
        r = ImportResult()
        assert r.created == 0
        assert r.updated == 0
        assert r.failed == 0
        assert r.errors == []

    def test_custom_values(self):
        r = ImportResult(created=3, updated=1, failed=2, errors=["err"])
        assert r.created == 3
        assert r.updated == 1
        assert r.failed == 2
        assert r.errors == ["err"]


# ---------------------------------------------------------------------------
# Тесты insert_only
# ---------------------------------------------------------------------------


class TestInsertOnly:
    def test_inserts_new_rows(self, valid_csv):
        imp = _StubImporter()
        result = imp.import_file(valid_csv, "csv", "insert_only")
        assert result.created == 2
        assert result.updated == 0
        assert result.failed == 0
        assert len(imp.store) == 2

    def test_skips_existing_rows(self, valid_csv):
        imp = _StubImporter()
        imp.store.append({"name": "alpha", "value": "1"})
        result = imp.import_file(valid_csv, "csv", "insert_only")
        assert result.created == 1  # beta — новый, alpha — пропущен

    def test_records_error_on_exception(self, valid_csv):
        imp = _RaisingImporter()
        result = imp.import_file(valid_csv, "csv", "insert_only")
        assert result.failed == 2
        assert len(result.errors) == 2

    def test_json_format(self, valid_json):
        imp = _StubImporter()
        result = imp.import_file(valid_json, "json", "insert_only")
        assert result.created == 2


# ---------------------------------------------------------------------------
# Тесты upsert
# ---------------------------------------------------------------------------


class TestUpsert:
    def test_creates_new_rows(self, valid_csv):
        imp = _StubImporter()
        result = imp.import_file(valid_csv, "csv", "upsert")
        assert result.created == 2
        assert result.updated == 0

    def test_updates_existing_rows(self, valid_csv):
        imp = _StubImporter()
        imp.store.append({"name": "alpha", "value": "old"})
        result = imp.import_file(valid_csv, "csv", "upsert")
        assert result.created == 1
        assert result.updated == 1
        assert imp.store[0]["value"] == "1"

    def test_records_error_on_exception(self, valid_csv):
        imp = _RaisingImporter()
        result = imp.import_file(valid_csv, "csv", "upsert")
        assert result.failed == 2

    def test_xlsx_format(self, valid_xlsx):
        imp = _StubImporter()
        result = imp.import_file(valid_xlsx, "xlsx", "upsert")
        assert result.created == 2

    def test_xlsx_blank_rows_skipped(self, tmp_path):
        """Пустые строки в xlsx (all None) должны игнорироваться."""
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["name", "value"])
        ws.append(["alpha", "1"])
        ws.append([None, None])  # пустая строка
        ws.append(["beta", "2"])
        p = tmp_path / "blank_rows.xlsx"
        wb.save(p)
        imp = _StubImporter()
        result = imp.import_file(p, "xlsx", "upsert")
        assert result.created == 2


# ---------------------------------------------------------------------------
# Тесты replace
# ---------------------------------------------------------------------------


class TestReplace:
    def test_deletes_all_then_inserts(self, valid_csv):
        imp = _StubImporter()
        imp.store.append({"name": "old_record", "value": "0"})
        result = imp.import_file(valid_csv, "csv", "replace")
        assert result.created == 2
        names = [r["name"] for r in imp.store]
        assert "old_record" not in names

    def test_records_error_on_exception(self, valid_csv):
        imp = _RaisingImporter()
        result = imp.import_file(valid_csv, "csv", "replace")
        assert result.failed == 2


# ---------------------------------------------------------------------------
# Тесты валидации и ошибок
# ---------------------------------------------------------------------------


class TestValidation:
    def test_missing_required_field_in_csv(self, missing_field_csv):
        imp = _StubImporter()
        result = imp.import_file(missing_field_csv, "csv", "insert_only")
        assert result.failed == 1
        assert result.errors[0].startswith("Строка 1:")

    def test_unsupported_format_raises(self, valid_csv):
        imp = _StubImporter()
        with pytest.raises(ValueError, match="Неподдерживаемый формат"):
            imp.import_file(valid_csv, "xml", "insert_only")

    def test_invalid_mode_raises(self, valid_csv):
        imp = _StubImporter()
        with pytest.raises(ValueError, match="Неподдерживаемый режим"):
            imp.import_file(valid_csv, "csv", "bad_mode")

    def test_json_not_list_raises(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text(json.dumps({"name": "x"}), encoding="utf-8")
        imp = _StubImporter()
        with pytest.raises(ValueError, match="JSON должен содержать массив"):
            imp.import_file(p, "json", "insert_only")
