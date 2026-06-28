"""
Сервис обогащения позиций вишлиста данными с маркетплейсов.

При добавлении товара по URL маркетплейса система пытается автоматически
подтянуть название и текущую цену через marketplace_hub.
Ошибки обрабатываются молча — пользователь получает позицию в любом случае.
"""

from __future__ import annotations

import logging
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

_logger = logging.getLogger(__name__)

_MARKETPLACE_URL_PATTERNS: list[tuple[str, str]] = [
    (r"wildberries\.ru", "wb"),
    (r"wb\.ru", "wb"),
    (r"ozon\.ru", "ozon"),
    (r"megamarket\.ru", "megamarket"),
    (r"market\.yandex\.ru", "yandex_market"),
    (r"aliexpress\.ru", "aliexpress"),
    (r"aliexpress\.com", "aliexpress"),
    (r"avito\.ru", "avito"),
    (r"kazanexpress\.ru", "kazan_express"),
]


def detect_marketplace(url: str) -> str | None:
    """Определить идентификатор маркетплейса по URL."""
    if not url:
        return None
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return None
    for pattern, marketplace_id in _MARKETPLACE_URL_PATTERNS:
        if re.search(pattern, host):
            return marketplace_id
    return None


def _extract_search_hint(url: str) -> str:
    """
    Извлечь подсказку для поискового запроса из URL.

    Разбивает путь URL на слова (исключая числа и очень короткие части)
    и возвращает строку для использования в search_prices().
    Возвращает пустую строку если подсказку извлечь не удалось.
    """
    try:
        path = urlparse(url).path
        parts = re.split(r"[/\-_]", path)
        words = [p for p in parts if len(p) > 3 and not p.isdigit()]
        return " ".join(words[:5])
    except Exception:
        return ""


def enrich_from_marketplace_url(url: str) -> dict:
    """
    Попытаться получить название и цену товара с маркетплейса по URL.

    Returns:
        dict с ключами 'name' (str | None) и 'price' (Decimal | None).
        Оба значения None если обогащение не удалось.
    """
    result: dict = {"name": None, "price": None}

    marketplace_id = detect_marketplace(url)
    if not marketplace_id:
        return result

    search_hint = _extract_search_hint(url)
    if not search_hint:
        return result

    try:
        from marketplace_hub.clients.registry import get_monitoring_client

        client = get_monitoring_client(marketplace_id)
        if client is None:
            return result

        items = client.search_prices(query=search_hint, limit=1)
        if not items:
            return result

        first = items[0]
        name = first.get("name") or first.get("title")
        raw_price = first.get("price")
        if name:
            result["name"] = str(name)[:255]
        if raw_price is not None:
            try:
                result["price"] = Decimal(str(raw_price))
            except InvalidOperation:
                pass
    except Exception as exc:
        _logger.debug("wishlist enrich failed for %s: %s", url, exc)

    return result
