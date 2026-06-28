"""
Сервис мониторинга цен: запрашивает маркетплейс и сохраняет снимки цен.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation


from marketplace_hub.clients.base import MarketplaceClientError
from marketplace_hub.clients.registry import get_monitoring_client
from marketplace_hub.models import MarketplacePriceSnapshot


def check_prices(
    marketplace_id: str, query: str, limit: int = 20
) -> list:
    """
    Выполнить поиск цен на маркетплейсе и сохранить снимки.

    Использует get_monitoring_client() — возвращает любой известный клиент
    независимо от наличия seller-токена.  Маркетплейсы с
    ``supports_public_search=False`` (Ozon, Авито, AliExpress,
    Яндекс.Маркет, KazanExpress) требуют авторизации: при её отсутствии
    search_prices поднимает MarketplaceClientError, которая здесь
    перехватывается и возвращается пустой список.

    Для маркетплейсов с публичным поиском (WB, Мегамаркет) работает
    без seller-токена.

    Returns:
        Список созданных MarketplacePriceSnapshot (пустой при ошибке или
        если маркетплейс не найден в реестре).
    """

    client = get_monitoring_client(marketplace_id)
    if client is None:
        return []

    try:
        items = client.search_prices(query=query, limit=limit)
    except MarketplaceClientError:
        return []

    snapshots: list[MarketplacePriceSnapshot] = []
    for item in items:
        try:
            price = Decimal(str(item.get("price", 0) or 0))
        except InvalidOperation:
            price = Decimal("0.00")

        price_original_raw = item.get("price_original")
        try:
            price_original = (
                Decimal(str(price_original_raw))
                if price_original_raw is not None
                else None
            )
        except InvalidOperation:
            price_original = None

        snap = MarketplacePriceSnapshot.objects.create(
            marketplace=marketplace_id,
            sku=str(item.get("sku", "")),
            name=str(item.get("name", "")),
            brand=str(item.get("brand", "")),
            price=price,
            price_original=price_original,
            rating=item.get("rating"),
            reviews_count=item.get("reviews_count"),
            url=str(item.get("url", "")),
            query=query,
        )
        snapshots.append(snap)

    return snapshots
