"""
Celery-задачи мультиагентной системы.

run_pipeline_task — выполняет основной pipeline агентов в фоновом воркере.
Вызывается из views_agents.py после того, как диалог уточнения завершён.

cleanup_stale_pipelines — периодическая задача (beat), которая обнаруживает
pipeline'ы, зависшие в статусе RUNNING дольше STALE_PIPELINE_MINUTES минут
(Celery-воркер мог упасть на середине), и помечает их как FAILED с ясным
сообщением.  Запускается каждые 10 минут через Celery Beat.

reindex_document_task — фоновая переиндексация KnowledgeDocument.
Вызывается из сигнала reindex_knowledge_document вместо синхронного
index_document, чтобы не блокировать request-цикл при замене файла.
"""

from __future__ import annotations

import logging

from celery import shared_task

_logger = logging.getLogger(__name__)

STALE_PIPELINE_MINUTES: int = 30
STALE_AWAITING_REPLY_MINUTES: int = 240


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=15,
    name="ai_assistant.tasks.run_pipeline_task",
)
def run_pipeline_task(self, pipeline_id: int) -> None:
    """
    Фоновое выполнение мультиагентного pipeline.

    Загружает AgentPipeline по id, запускает RouterService._execute_pipeline
    и сохраняет результат в модели.  При транзитивных ошибках (DB, сеть)
    повторяет выполнение до 3 раз с задержкой 15 секунд.
    """
    from ai_assistant.agents.router import RouterService
    from ai_assistant.models import AgentPipeline

    _logger.info("Celery: starting pipeline %s", pipeline_id)
    try:
        pipeline = AgentPipeline.objects.get(pk=pipeline_id)
    except AgentPipeline.DoesNotExist:
        _logger.error("Celery: pipeline %s not found — skipping", pipeline_id)
        return

    router = RouterService()
    try:
        router._execute_pipeline(pipeline)
        _logger.info("Celery: pipeline %s completed with status %s", pipeline_id, pipeline.status)
    except Exception as exc:
        _logger.exception("Celery: pipeline %s failed unexpectedly", pipeline_id)
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            _logger.error("Celery: pipeline %s exceeded max retries — marking FAILED", pipeline_id)
            try:
                pipeline.refresh_from_db()
                if pipeline.status not in (
                    AgentPipeline.Status.COMPLETED,
                    AgentPipeline.Status.FAILED,
                ):
                    pipeline.status = AgentPipeline.Status.FAILED
                    pipeline.result = f"Ошибка после {self.max_retries} попыток: {exc}"
                    pipeline.save(update_fields=["status", "result"])
            except Exception:
                _logger.exception("Celery: could not mark pipeline %s as FAILED", pipeline_id)


@shared_task(name="ai_assistant.tasks.cleanup_stale_pipelines")
def cleanup_stale_pipelines() -> dict[str, int]:
    """
    Обнаруживает pipeline'ы, застрявшие в статусе RUNNING или AWAITING_REPLY,
    и помечает их как FAILED.

    RUNNING:         зависший воркер — таймаут STALE_PIPELINE_MINUTES (30 мин).
    AWAITING_REPLY:  пользователь не ответил — таймаут STALE_AWAITING_REPLY_MINUTES (240 мин).

    Возвращает словарь {"marked_failed": N} для удобства логирования и тестов.
    """
    from django.db.models import Q
    from django.utils import timezone

    from ai_assistant.models import AgentPipeline

    now = timezone.now()
    cutoff_running = now - timezone.timedelta(minutes=STALE_PIPELINE_MINUTES)
    cutoff_awaiting = now - timezone.timedelta(minutes=STALE_AWAITING_REPLY_MINUTES)

    stale_qs = AgentPipeline.objects.filter(
        Q(
            status=AgentPipeline.Status.RUNNING,
            updated_at__lt=cutoff_running,
        )
        | Q(
            status=AgentPipeline.Status.AWAITING_REPLY,
            updated_at__lt=cutoff_awaiting,
        )
    )

    count = 0
    for pipeline in stale_qs.iterator():
        is_awaiting = pipeline.status == AgentPipeline.Status.AWAITING_REPLY
        timeout_minutes = STALE_AWAITING_REPLY_MINUTES if is_awaiting else STALE_PIPELINE_MINUTES
        reason = "пользователь не ответил" if is_awaiting else "воркер не отвечал"
        _logger.warning(
            "Stale pipeline detected: id=%s status=%s updated_at=%s — marking FAILED",
            pipeline.pk,
            pipeline.status,
            pipeline.updated_at,
        )
        pipeline.status = AgentPipeline.Status.FAILED
        pipeline.result = (
            f"Pipeline автоматически помечен как FAILED: {reason} "
            f"более {timeout_minutes} минут (последнее обновление: "
            f"{pipeline.updated_at.strftime('%Y-%m-%d %H:%M:%S UTC')})."
        )
        pipeline.save(update_fields=["status", "result"])
        count += 1

    if count:
        _logger.error(
            "cleanup_stale_pipelines: marked %d pipeline(s) as FAILED", count
        )
    else:
        _logger.info("cleanup_stale_pipelines: no stale pipelines found")

    return {"marked_failed": count}


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    name="ai_assistant.tasks.reindex_document_task",
)
def reindex_document_task(self, doc_id: int) -> dict[str, int | str]:
    """
    Фоновая переиндексация KnowledgeDocument.

    Загружает документ по id и вызывает index_document.
    При транзитивных ошибках повторяет до 3 раз с задержкой 30 секунд.
    Возвращает словарь {"doc_id": doc_id, "chunks": N} при успехе.
    """
    from ai_assistant.models import KnowledgeDocument
    from ai_assistant.rag.indexer import IndexingError, index_document

    _logger.info("Celery: reindex_document_task starting for doc_id=%s", doc_id)
    try:
        doc = KnowledgeDocument.objects.get(pk=doc_id)
    except KnowledgeDocument.DoesNotExist:
        _logger.error(
            "Celery: reindex_document_task — doc_id=%s not found, skipping", doc_id
        )
        return {"doc_id": doc_id, "chunks": 0, "status": "not_found"}

    try:
        chunks = index_document(doc)
        _logger.info(
            "Celery: reindex_document_task completed for doc_id=%s, chunks=%s",
            doc_id,
            chunks,
        )
        return {"doc_id": doc_id, "chunks": chunks, "status": "ok"}
    except IndexingError as exc:
        _logger.error(
            "Celery: reindex_document_task IndexingError for doc_id=%s: %s",
            doc_id,
            exc,
        )
        return {"doc_id": doc_id, "chunks": 0, "status": "indexing_error"}
    except Exception as exc:
        _logger.exception(
            "Celery: reindex_document_task unexpected error for doc_id=%s", doc_id
        )
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            _logger.error(
                "Celery: reindex_document_task exceeded max retries for doc_id=%s",
                doc_id,
            )
            return {"doc_id": doc_id, "chunks": 0, "status": "failed"}
