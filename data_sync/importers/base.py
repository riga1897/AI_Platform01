"""
Базовый класс для импортёров данных.

Определяет общий интерфейс и логику чтения файлов (CSV / JSON / xlsx).
Конкретные импортёры реализуют методы _insert, _upsert и _delete_all.
"""

from __future__ import annotations

import csv
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ImportResult:
    """Итоговая статистика операции импорта."""

    created: int = 0
    updated: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)


class BaseImporter(ABC):
    """
    Абстрактный базовый импортёр.

    Subclasses:
        REQUIRED_FIELDS — список обязательных полей строки.
        _insert(row)    — создать запись, вернуть True если создана.
        _upsert(row)    — создать или обновить, вернуть True если создана.
        _delete_all()   — удалить все записи (режим replace).
    """

    REQUIRED_FIELDS: list[str] = []

    SUPPORTED_FORMATS = ("csv", "json", "xlsx")

    def import_file(
        self,
        file_path: Path,
        file_format: str,
        mode: str = "upsert",
    ) -> ImportResult:
        """
        Импортировать данные из файла.

        Args:
            file_path:   путь к файлу.
            file_format: csv | json | xlsx.
            mode:        insert_only | upsert | replace.

        Returns:
            ImportResult с статистикой.

        Raises:
            ValueError: если формат или режим не поддерживаются.
        """
        if file_format not in self.SUPPORTED_FORMATS:
            raise ValueError(f"Неподдерживаемый формат: {file_format!r}")
        if mode not in ("insert_only", "upsert", "replace"):
            raise ValueError(f"Неподдерживаемый режим: {mode!r}")

        result = ImportResult()
        rows = self._read_file(file_path, file_format)

        if mode == "replace":
            self._delete_all()

        for i, row in enumerate(rows, start=1):
            validation_errors = self._validate_row(row)
            if validation_errors:
                result.failed += 1
                result.errors.append(f"Строка {i}: {'; '.join(validation_errors)}")
                continue
            try:
                if mode == "insert_only":
                    created = self._insert(row)
                    if created:
                        result.created += 1
                    else:
                        result.failed += 1
                        result.errors.append(f"Строка {i}: запись уже существует")
                else:
                    created = self._upsert(row)
                    if created:
                        result.created += 1
                    else:
                        result.updated += 1
            except Exception as exc:  # noqa: BLE001
                result.failed += 1
                result.errors.append(f"Строка {i}: {exc}")

        return result

    def _read_file(self, file_path: Path, file_format: str) -> list[dict[str, Any]]:
        if file_format == "csv":
            return self._read_csv(file_path)
        if file_format == "json":
            return self._read_json(file_path)
        return self._read_xlsx(file_path)

    def _read_csv(self, file_path: Path) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        with open(file_path, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                rows.append(dict(row))
        return rows

    def _read_json(self, file_path: Path) -> list[dict[str, Any]]:
        with open(file_path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise ValueError("JSON должен содержать массив объектов")
        return data

    def _read_xlsx(self, file_path: Path) -> list[dict[str, Any]]:
        import openpyxl  # noqa: PLC0415

        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        ws = wb.active
        rows: list[dict[str, Any]] = []
        headers: list[str] | None = None
        for raw_row in ws.iter_rows(values_only=True):  # type: ignore[union-attr]
            if headers is None:
                headers = [str(h) if h is not None else "" for h in raw_row]
                continue
            if all(v is None for v in raw_row):
                continue
            row = {headers[i]: (str(v) if v is not None else "") for i, v in enumerate(raw_row)}
            rows.append(row)
        wb.close()
        return rows

    def _validate_row(self, row: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        for field_name in self.REQUIRED_FIELDS:
            if not str(row.get(field_name, "") or "").strip():
                errors.append(f"Поле '{field_name}' обязательно")
        return errors

    @abstractmethod
    def _insert(self, row: dict[str, Any]) -> bool:
        """Создать запись. Вернуть True если создана, False если уже существует."""

    @abstractmethod
    def _upsert(self, row: dict[str, Any]) -> bool:
        """Создать или обновить запись. Вернуть True если создана, False если обновлена."""

    @abstractmethod
    def _delete_all(self) -> None:
        """Удалить все записи модели (для режима replace)."""
