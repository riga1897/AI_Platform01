"""
Management-команда: переиндексировать все (или отфильтрованные) KnowledgeDocument.

Примеры:
    # Все документы в статусах PENDING и FAILED
    python manage.py reindex_all_documents

    # Только конкретные статусы
    python manage.py reindex_all_documents --status PENDING --status FAILED

    # Только конкретный scope
    python manage.py reindex_all_documents --scope knowledge_base

    # Предварительный просмотр без реальной индексации
    python manage.py reindex_all_documents --dry-run
"""

from __future__ import annotations

from django.core.management.base import BaseCommand

from ai_assistant.models import KnowledgeDocument
from ai_assistant.rag.indexer import IndexingError, index_document

_ALL_STATUSES = [s.value for s in KnowledgeDocument.Status]
_DEFAULT_STATUSES = [
    KnowledgeDocument.Status.PENDING,
    KnowledgeDocument.Status.FAILED,
]


class Command(BaseCommand):
    help = (
        "Переиндексировать все KnowledgeDocument (или отфильтрованные по статусу/scope). "
        "По умолчанию обрабатываются документы со статусами PENDING и FAILED."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--status",
            dest="statuses",
            action="append",
            choices=_ALL_STATUSES,
            metavar="STATUS",
            help=(
                f"Обрабатывать только документы с данным статусом. "
                f"Допустимые значения: {', '.join(_ALL_STATUSES)}. "
                f"Можно передать несколько раз. "
                f"По умолчанию: PENDING и FAILED."
            ),
        )
        parser.add_argument(
            "--scope",
            dest="scope",
            default=None,
            help="Обрабатывать только документы с данным scope (например, knowledge_base).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            default=False,
            help="Не выполнять реальную индексацию — только показать, что будет обработано.",
        )

    def handle(self, *args, **options) -> None:
        statuses: list[str] = options["statuses"] or [s.value for s in _DEFAULT_STATUSES]
        scope: str | None = options["scope"]
        dry_run: bool = options["dry_run"]

        qs = KnowledgeDocument.objects.filter(status__in=statuses)
        if scope is not None:
            qs = qs.filter(scope=scope)

        total = qs.count()

        if dry_run:
            self.stdout.write(
                self.style.WARNING(
                    f"[dry-run] Найдено документов для переиндексации: {total} "
                    f"(статусы: {', '.join(statuses)}"
                    + (f", scope: {scope}" if scope else "")
                    + "). Индексация не выполнялась."
                )
            )
            for doc in qs.only("id", "title", "status", "scope"):
                self.stdout.write(
                    f"  [dry-run] id={doc.pk} «{doc.title}» "
                    f"[{doc.get_status_display()}] scope={doc.scope}"
                )
            return

        if total == 0:
            self.stdout.write(
                self.style.WARNING(
                    "Документов, соответствующих фильтру, не найдено. Индексация не выполнялась."
                )
            )
            return

        self.stdout.write(
            f"Начинается переиндексация {total} документов "
            f"(статусы: {', '.join(statuses)}"
            + (f", scope: {scope}" if scope else "")
            + ")…"
        )

        indexed = 0
        failed = 0
        skipped = 0

        for doc in qs.only("id", "title", "status", "scope", "file", "error_message", "chunks_count"):
            # Пропускаем документы, которые уже индексирует другой worker,
            # чтобы не конкурировать с выполняющейся индексацией.
            if doc.status == KnowledgeDocument.Status.INDEXING:
                self.stdout.write(
                    self.style.WARNING(
                        f"  ~ id={doc.pk} «{doc.title}» — пропущен (статус INDEXING, "
                        f"уже обрабатывается другим процессом)."
                    )
                )
                skipped += 1
                continue

            self.stdout.write(
                f"  Обрабатывается id={doc.pk} «{doc.title}» [{doc.get_status_display()}]…"
            )
            try:
                chunks = index_document(doc)
                self.stdout.write(
                    self.style.SUCCESS(
                        f"  ✓ id={doc.pk} — проиндексировано чанков: {chunks}"
                    )
                )
                indexed += 1
            except IndexingError as exc:
                self.stderr.write(
                    self.style.ERROR(
                        f"  ✗ id={doc.pk} — IndexingError: {exc}"
                    )
                )
                failed += 1
            except Exception as exc:  # noqa: BLE001
                self.stderr.write(
                    self.style.ERROR(
                        f"  ✗ id={doc.pk} — неожиданная ошибка: {exc}"
                    )
                )
                failed += 1

        self.stdout.write(
            "\nИтог: "
            + self.style.SUCCESS(f"проиндексировано — {indexed}")
            + f", "
            + (self.style.ERROR(f"ошибок — {failed}") if failed else f"ошибок — {failed}")
            + f", пропущено — {skipped}."
        )
