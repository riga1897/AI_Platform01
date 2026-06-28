"""
Management-команда export_data.

Создаёт ExportJob и ставит задачу run_export_job в очередь Celery.
Экспорт выполняется асинхронно — не блокирует основной поток.

Использование:
    python manage.py export_data --model=nodes --format=csv --output=media/exports/nodes.csv
    python manage.py export_data --model=products --format=json --node-id=5
"""

from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand

from data_sync.models import ExportJob

VALID_MODELS = ("nodes", "products")
VALID_FORMATS = ("csv", "json", "xlsx")


class Command(BaseCommand):
    help = "Поставить задачу экспорта в очередь Celery (выполняется асинхронно)."

    def add_arguments(self, parser):  # type: ignore[override]
        parser.add_argument(
            "--model",
            required=True,
            choices=list(VALID_MODELS),
            help="Модель для экспорта: nodes или products.",
        )
        parser.add_argument(
            "--format",
            dest="file_format",
            required=True,
            choices=list(VALID_FORMATS),
            help="Формат файла: csv, json или xlsx.",
        )
        parser.add_argument(
            "--output",
            default=None,
            help="Путь к выходному файлу (по умолчанию: media/exports/<model>.<format>).",
        )
        parser.add_argument(
            "--node-id",
            dest="node_id",
            type=int,
            default=None,
            help="Фильтровать товары по ID узла сети (только для --model=products).",
        )

    def handle(self, *args, **options):  # type: ignore[override]
        model_name: str = options["model"]
        file_format: str = options["file_format"]
        node_id: int | None = options.get("node_id")

        raw_output = options.get("output")
        output_path = Path(raw_output) if raw_output else Path(f"media/exports/{model_name}.{file_format}")

        job = ExportJob.objects.create(
            model_name=model_name,
            file_format=file_format,
            output_path=str(output_path),
            node_id_filter=node_id,
            status=ExportJob.Status.PENDING,
        )

        from data_sync.tasks import run_export_job

        run_export_job.delay(job.pk)

        self.stdout.write(
            self.style.SUCCESS(
                f"Задача экспорта поставлена в очередь (ExportJob #{job.pk})."
            )
        )
