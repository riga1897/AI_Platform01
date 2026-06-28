"""
Celery-задачи хаба маркетплейсов.

check_marketplace_prices_task — выполняет один запрос мониторинга цен
для заданного маркетплейса и поискового запроса, сохраняет снимки цен.
Запускается планировщиком Celery Beat по расписанию из settings.py
(CELERY_BEAT_SCHEDULE), по одному вызову на каждую пару marketplace/query.
"""

from __future__ import annotations

import logging

from celery import shared_task

_logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    max_retries=2,
    default_retry_delay=60,
    name="marketplace_hub.tasks.check_marketplace_prices_task",
)
def check_marketplace_prices_task(
    self,
    marketplace_id: str,
    query: str,
    limit: int = 20,
) -> dict:
    """
    Фоновая задача мониторинга цен маркетплейса.

    Вызывает price_monitor.check_prices() и возвращает количество
    сохранённых снимков.  При транзитивных ошибках (сеть, таймаут)
    повторяет попытку до 2 раз с задержкой 60 секунд.

    Args:
        marketplace_id: Идентификатор маркетплейса (wb, ozon, megamarket, …).
        query: Поисковый запрос для мониторинга цен.
        limit: Максимальное число позиций за один вызов (default 20).

    Returns:
        dict с полями marketplace_id, query, snapshots_created.
    """
    from marketplace_hub.price_monitor import check_prices

    _logger.info(
        "Celery Beat: price check — marketplace=%s query=%r limit=%d",
        marketplace_id,
        query,
        limit,
    )
    try:
        snapshots = check_prices(marketplace_id=marketplace_id, query=query, limit=limit)
        count = len(snapshots)
        _logger.info(
            "Celery Beat: price check done — marketplace=%s query=%r snapshots=%d",
            marketplace_id,
            query,
            count,
        )
        return {"marketplace_id": marketplace_id, "query": query, "snapshots_created": count}
    except Exception as exc:
        _logger.warning(
            "Celery Beat: price check failed — marketplace=%s query=%r error=%s; retrying",
            marketplace_id,
            query,
            exc,
        )
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            _logger.error(
                "Celery Beat: price check exceeded max retries — marketplace=%s query=%r",
                marketplace_id,
                query,
            )
            return {"marketplace_id": marketplace_id, "query": query, "snapshots_created": 0}
