"""
Management-команда: загрузить файл TXT/PDF в базу знаний и проиндексировать.

Пример:
    poetry run python manage.py ingest_document path/to/file.pdf \
        --title "Регламент возвратов" --scope knowledge_base \
        --visibility PUBLIC
"""

from __future__ import annotations

from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand, CommandError

from ai_assistant.models import SCOPE_CHOICES, KnowledgeDocument
from ai_assistant.rag.indexer import IndexingError, index_document
from ai_assistant.rag.parser import UnsupportedFormatError, sniff_format

_SCOPES = [s for s, _ in SCOPE_CHOICES]


class Command(BaseCommand):
    help = "Загрузить TXT/PDF в KnowledgeDocument и проиндексировать"

    def add_arguments(self, parser):
        # Принимаем путь и как позиционный аргумент (`ingest_document file.txt`),
        # и как именованный (`--path file.txt`) — для совместимости со
        # спецификацией.
        parser.add_argument(
            "path",
            type=str,
            nargs="?",
            default=None,
            help="Путь к файлу TXT/PDF (можно также через --path)",
        )
        parser.add_argument(
            "--path",
            dest="path_opt",
            type=str,
            default=None,
            help="Путь к файлу TXT/PDF (альтернатива позиционному аргументу)",
        )
        parser.add_argument("--title", required=True, help="Заголовок документа")
        parser.add_argument(
            "--scope",
            default="knowledge_base",
            choices=_SCOPES,
            help="Сценарий (default: knowledge_base)",
        )
        parser.add_argument(
            "--visibility",
            default="PUBLIC",
            choices=["PUBLIC", "STAFF_ONLY"],
            help="Видимость документа (default: PUBLIC)",
        )

    def handle(self, *args, **opts):
        raw_path = opts.get("path") or opts.get("path_opt")
        if not raw_path:
            raise CommandError("Укажите путь к файлу: позиционно или через --path.")
        path = Path(raw_path)
        if not path.exists() or not path.is_file():
            raise CommandError(f"Файл не найден: {path}")

        with path.open("rb") as fh:
            data = fh.read()
        try:
            fmt = sniff_format(data)
        except UnsupportedFormatError as exc:
            raise CommandError(str(exc)) from exc

        with path.open("rb") as fh:
            doc = KnowledgeDocument(
                title=opts["title"],
                scope=opts["scope"],
                visibility=opts["visibility"],
                format=fmt,
            )
            doc.file.save(path.name, File(fh), save=True)

        self.stdout.write(f"Загружен документ id={doc.pk}, формат={fmt}")
        try:
            count = index_document(doc)
        except IndexingError as exc:
            raise CommandError(f"Индексация провалилась: {exc}") from exc
        self.stdout.write(self.style.SUCCESS(f"Проиндексировано чанков: {count}"))
