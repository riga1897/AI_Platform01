"""
Celery-задачи для фонового выполнения импорта и экспорта данных.

run_import_job — принимает job_id и полный путь к файлу, запускает импортёр
и обновляет ImportJob (RUNNING → DONE / FAILED).

run_export_job — принимает job_id, запускает экспортёр и обновляет ExportJob
(RUNNING → DONE / FAILED). Путь к файлу и параметры берутся из ExportJob.
"""

from __future__ import annotations

import logging
from pathlib import Path

from celery import shared_task
from django.utils import timezone

_logger = logging.getLogger(__name__)


@shared_task(
    name="data_sync.tasks.run_import_job",
)
def run_import_job(job_id: int, file_path: str) -> dict:
    """
    Фоновая задача импорта данных из файла.

    Загружает ImportJob по job_id, выполняет импортёр и обновляет статус.

    Args:
        job_id: Первичный ключ ImportJob.
        file_path: Полный путь к файлу импорта.

    Returns:
        dict с полями job_id, status, created, updated, failed.
    """
    from data_sync.importers.network_nodes import NetworkNodeImporter
    from data_sync.importers.products import ProductImporter
    from data_sync.models import ImportJob

    _importers = {
        "nodes": NetworkNodeImporter,
        "products": ProductImporter,
    }

    try:
        job = ImportJob.objects.get(pk=job_id)
    except ImportJob.DoesNotExist:
        _logger.error("run_import_job: ImportJob #%d не найден", job_id)
        return {"job_id": job_id, "status": "not_found"}

    job.status = ImportJob.Status.RUNNING
    job.save(update_fields=["status"])

    importer = _importers[job.model_name]()
    path = Path(file_path)

    try:
        result = importer.import_file(path, job.file_format, job.import_mode)
        job.status = ImportJob.Status.DONE
        job.records_created = result.created
        job.records_updated = result.updated
        job.records_failed = result.failed
        job.errors = "\n".join(result.errors)
        _logger.info(
            "run_import_job: job #%d завершён — создано %d, обновлено %d, ошибок %d",
            job_id,
            result.created,
            result.updated,
            result.failed,
        )
        return {
            "job_id": job_id,
            "status": "done",
            "created": result.created,
            "updated": result.updated,
            "failed": result.failed,
        }
    except Exception as exc:  # noqa: BLE001
        job.status = ImportJob.Status.FAILED
        job.errors = str(exc)
        _logger.exception("run_import_job: job #%d завершился ошибкой: %s", job_id, exc)
        return {"job_id": job_id, "status": "failed", "error": str(exc)}
    finally:
        job.completed_at = timezone.now()
        job.save()


@shared_task(
    name="data_sync.tasks.run_export_job",
)
def run_export_job(job_id: int) -> dict:
    """
    Фоновая задача экспорта данных в файл.

    Загружает ExportJob по job_id, выполняет экспортёр и обновляет статус.
    Путь к файлу и параметры фильтрации берутся из самого ExportJob.

    Args:
        job_id: Первичный ключ ExportJob.

    Returns:
        dict с полями job_id, status, records_exported.
    """
    from data_sync.exporters.network_nodes import NetworkNodeExporter
    from data_sync.exporters.products import ProductExporter
    from data_sync.models import ExportJob

    _exporters = {
        "nodes": NetworkNodeExporter,
        "products": ProductExporter,
    }

    try:
        job = ExportJob.objects.get(pk=job_id)
    except ExportJob.DoesNotExist:
        _logger.error("run_export_job: ExportJob #%d не найден", job_id)
        return {"job_id": job_id, "status": "not_found"}

    job.status = ExportJob.Status.RUNNING
    job.save(update_fields=["status"])

    exporter = _exporters[job.model_name]()
    output_path = Path(job.output_path)

    filters: dict = {}
    if job.node_id_filter is not None:
        filters["node_id"] = job.node_id_filter

    try:
        count = exporter.export_to(output_path, job.file_format, **filters)
        job.status = ExportJob.Status.DONE
        job.records_exported = count
        _logger.info(
            "run_export_job: job #%d завершён — %d записей → %s",
            job_id,
            count,
            output_path,
        )
        return {"job_id": job_id, "status": "done", "records_exported": count}
    except Exception as exc:  # noqa: BLE001
        job.status = ExportJob.Status.FAILED
        job.errors = str(exc)
        _logger.exception("run_export_job: job #%d завершился ошибкой: %s", job_id, exc)
        return {"job_id": job_id, "status": "failed", "error": str(exc)}
    finally:
        job.completed_at = timezone.now()
        job.save()
