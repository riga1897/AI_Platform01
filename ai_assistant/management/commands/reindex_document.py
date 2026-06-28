"""
Management-команда: вручную переиндексировать KnowledgeDocument по его ID.

Пример (синхронно):
    python manage.py reindex_document 42

Пример (асинхронно через Celery):
    python manage.py reindex_document 42 --async
"""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from ai_assistant.models import KnowledgeDocument
from ai_assistant.rag.indexer import IndexingError, index_document


class Command(BaseCommand):
    help = "Переиндексировать KnowledgeDocument — пересчитать чанки и эмбеддинги."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "doc_id",
            type=int,
            help="ID документа KnowledgeDocument для переиндексации.",
        )
        parser.add_argument(
            "--async",
            action="store_true",
            dest="use_async",
            default=False,
            help="Диспетчеризовать задачу через Celery вместо синхронного выполнения.",
        )

    def handle(self, *args, **options) -> None:
        doc_id: int = options["doc_id"]
        use_async: bool = options["use_async"]

        try:
            doc = KnowledgeDocument.objects.get(pk=doc_id)
        except KnowledgeDocument.DoesNotExist:
            raise CommandError(f"Документ с id={doc_id} не найден.") from None

        self.stdout.write(
            f"Переиндексируется документ id={doc_id}: «{doc.title}» "
            f"(статус: {doc.get_status_display()})"
        )

        if use_async:
            from ai_assistant.tasks import reindex_document_task

            reindex_document_task.delay(doc_id)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Задача переиндексации для id={doc_id} отправлена в очередь Celery."
                )
            )
            return

        try:
            count = index_document(doc)
        except IndexingError as exc:
            raise CommandError(f"Индексация провалилась: {exc}") from exc

        self.stdout.write(
            self.style.SUCCESS(f"Готово: проиндексировано чанков — {count}.")
        )
