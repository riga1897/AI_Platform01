"""
Базовый класс для экспортёров данных.

Определяет интерфейс и методы записи в CSV / JSON / XLSX.
"""

from __future__ import annotations

import csv
import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class BaseExporter(ABC):
    """
    Абстрактный базовый экспортёр.

    Subclasses реализуют:
        get_rows(**filters) — вернуть список словарей для записи.
        field_names         — список имён колонок в выводе.
    """

    SUPPORTED_FORMATS = ("csv", "json", "xlsx")

    @property
    @abstractmethod
    def field_names(self) -> list[str]:
        """Имена колонок в выходном файле."""

    @abstractmethod
    def get_rows(self, **filters: Any) -> list[dict[str, Any]]:
        """Вернуть данные для экспорта в виде списка словарей."""

    def export_to(
        self,
        output_path: Path,
        file_format: str = "csv",
        **filters: Any,
    ) -> int:
        """
        Экспортировать данные в файл.

        Args:
            output_path: путь к выходному файлу (создаётся автоматически).
            file_format: csv | json.
            **filters:   фильтры (передаются в get_rows).

        Returns:
            Количество экспортированных записей.

        Raises:
            ValueError: если формат не поддерживается.
        """
        if file_format not in self.SUPPORTED_FORMATS:
            raise ValueError(f"Неподдерживаемый формат: {file_format!r}")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        rows = self.get_rows(**filters)

        if file_format == "csv":
            self._write_csv(output_path, rows)
        elif file_format == "xlsx":
            self._write_xlsx(output_path, rows)
        else:
            self._write_json(output_path, rows)

        return len(rows)

    def _write_csv(self, path: Path, rows: list[dict[str, Any]]) -> None:
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=self.field_names)
            writer.writeheader()
            writer.writerows(rows)

    def _write_json(self, path: Path, rows: list[dict[str, Any]]) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2, default=str)

    def _write_xlsx(self, path: Path, rows: list[dict[str, Any]]) -> None:
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(self.field_names)
        for row in rows:
            ws.append(["" if (v := row.get(f)) is None else str(v) for f in self.field_names])
        wb.save(path)
