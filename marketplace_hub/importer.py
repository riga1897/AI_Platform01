"""
Сервис импорта товаров из маркетплейсов в Product-каталог.

Точка входа: import_products(marketplace_id, limit) → MarketplaceSyncLog.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation


from marketplace_hub.clients.base import MarketplaceClientError
from marketplace_hub.clients.registry import get_client
from marketplace_hub.models import MarketplaceSyncLog

_BATCH_SIZE = 100
_MAX_PAGES = 20


def import_products(marketplace_id: str, limit: int = 100) -> "MarketplaceSyncLog":
    """
    Импортировать товары из маркетплейса в таблицу network.Product.

    Алгоритм:
    1. Получает экземпляр клиента из реестра (None если не настроен).
    2. Итерирует постраничный Seller API через get_seller_cards(batch, cursor):
       - каждый адаптер возвращает (items, next_cursor) с курсором в своём формате
         (WB — updatedAt, Ozon — last_id, YM — nextPageToken, прочие — номер страницы);
       - цикл завершается когда next_cursor == "" или страниц набрано _MAX_PAGES.
    3. Для каждой карточки — update_or_create по полю sku.
    4. Создаёт и возвращает MarketplaceSyncLog.
    """

    client = get_client(marketplace_id)
    if client is None:
        return MarketplaceSyncLog.objects.create(
            marketplace=marketplace_id,
            status="failed",
            message=f"Маркетплейс {marketplace_id!r} не настроен или неизвестен",
        )

    # Collect all cards via pagination loop.
    all_cards: list[dict] = []
    cursor = ""
    pages_fetched = 0

    try:
        while pages_fetched < _MAX_PAGES:
            batch, next_cursor = client.get_seller_cards(
                limit=min(_BATCH_SIZE, limit - len(all_cards)) if limit else _BATCH_SIZE,
                cursor=cursor,
            )
            all_cards.extend(batch)
            pages_fetched += 1
            if not next_cursor or (limit and len(all_cards) >= limit):
                break
            cursor = next_cursor
    except MarketplaceClientError as exc:
        return MarketplaceSyncLog.objects.create(
            marketplace=marketplace_id,
            status="failed",
            message=str(exc),
        )

    cards = all_cards[:limit] if limit else all_cards

    from network.models import NetworkNode, Product

    node = (
        NetworkNode.objects.filter(node_type="FACTORY").first()
        or NetworkNode.objects.first()
    )

    imported = 0
    errors = 0
    error_msgs: list[str] = []

    for card in cards:
        sku = str(card.get("sku") or "").strip()
        if not sku:
            errors += 1
            error_msgs.append("Пустой SKU у карточки")
            continue

        if node is None:
            errors += 1
            error_msgs.append("Нет звена сети для привязки товара")
            break

        try:
            try:
                price = Decimal(str(card.get("price") or "0")).quantize(
                    Decimal("0.01")
                )
            except InvalidOperation:
                price = Decimal("0.00")

            Product.objects.update_or_create(
                sku=sku,
                defaults={
                    "name": str(card.get("name") or f"Товар {sku}")[:255],
                    "brand": str(card.get("brand") or "")[:100],
                    "price": price,
                    "stock": int(card.get("stock") or 0),
                    "network_node": node,
                    "model": str(card.get("model") or "")[:100],
                    "release_date": date.today(),
                },
            )
            imported += 1
        except Exception as exc:  # noqa: BLE001
            errors += 1
            error_msgs.append(str(exc)[:200])

    if errors == 0:
        status = "success"
    elif imported > 0:
        status = "partial"
    else:
        status = "failed"

    raw_warning = getattr(client, "import_warning", None)
    import_warning = raw_warning if isinstance(raw_warning, str) else ""

    return MarketplaceSyncLog.objects.create(
        marketplace=marketplace_id,
        status=status,
        imported_count=imported,
        error_count=errors,
        message="; ".join(error_msgs[:5]),
        warnings=import_warning,
    )
