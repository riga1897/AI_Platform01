"""
Management-команда import_data.

Создаёт ImportJob и ставит задачу run_import_job в очередь Celery.
Импорт выполняется асинхронно — не блокирует основной поток.

Использование:
    python manage.py import_data --model=nodes --file=nodes.csv --format=csv --mode=upsert
    python manage.py import_data --model=products --file=products.json --format=json --mode=insert_only
"""

from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from data_sync.models import ImportJob

VALID_MODELS = ("nodes", "products")
VALID_FORMATS = ("csv", "json", "xlsx")
VALID_MODES = ("insert_only", "upsert", "replace")


class Command(BaseCommand):
    help = "Поставить задачу импорта в очередь Celery (выполняется асинхронно)."

    def add_arguments(self, parser):  # type: ignore[override]
        parser.add_argument(
            "--model",
            required=True,
            choices=list(VALID_MODELS),
            help="Модель для импорта: nodes или products.",
        )
        parser.add_argument(
            "--file",
            required=True,
            help="Путь к файлу с данными.",
        )
        parser.add_argument(
            "--format",
            dest="file_format",
            required=True,
            choices=list(VALID_FORMATS),
            help="Формат файла: csv, json или xlsx.",
        )
        parser.add_argument(
            "--mode",
            default="upsert",
            choices=list(VALID_MODES),
            help="Режим импорта: insert_only, upsert (по умолчанию) или replace.",
        )

    def handle(self, *args, **options):  # type: ignore[override]
        model_name: str = options["model"]
        file_path = Path(options["file"])
        file_format: str = options["file_format"]
        mode: str = options["mode"]

        if not file_path.exists():
            raise CommandError(f"Файл не найден: {file_path}")

        abs_file_path = file_path.resolve()

        job = ImportJob.objects.create(
            file_name=file_path.name,
            model_name=model_name,
            file_format=file_format,
            import_mode=mode,
            status=ImportJob.Status.PENDING,
        )

        from data_sync.tasks import run_import_job

        run_import_job.delay(job.pk, str(abs_file_path))

        self.stdout.write(
            self.style.SUCCESS(
                f"Задача импорта поставлена в очередь (ImportJob #{job.pk})."
            )
        )
