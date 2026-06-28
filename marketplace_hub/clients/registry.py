"""
Реестр клиентов маркетплейсов.

Импорты адаптеров — отложенные (внутри функций), чтобы
избежать циклических зависимостей при старте Django.

Два резолвера:
  get_client()            — для seller API (импорт): требует is_configured()=True.
  get_monitoring_client() — для мониторинга цен (публичный поиск): возвращает
                            любой известный клиент; is_configured() не проверяется,
                            каждый адаптер сам решает, нужен ли ему токен для search_prices.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from marketplace_hub.clients.base import BaseMarketplaceClient

MARKETPLACE_META: list[dict[str, str]] = [
    {"id": "wb", "name": "Wildberries"},
    {"id": "ozon", "name": "Ozon"},
    {"id": "yandex_market", "name": "Яндекс.Маркет"},
    {"id": "megamarket", "name": "Мегамаркет"},
    {"id": "aliexpress", "name": "AliExpress"},
    {"id": "avito", "name": "Авито"},
    {"id": "kazan_express", "name": "KazanExpress"},
]


def _registry() -> dict[str, type["BaseMarketplaceClient"]]:
    from marketplace_hub.clients.aliexpress import AliExpressClient
    from marketplace_hub.clients.avito import AvitoClient
    from marketplace_hub.clients.kazan_express import KazanExpressClient
    from marketplace_hub.clients.megamarket import MegamarketClient
    from marketplace_hub.clients.ozon import OzonClient
    from marketplace_hub.clients.wb import WildberriesClient
    from marketplace_hub.clients.yandex_market import YandexMarketClient

    return {
        "wb": WildberriesClient,
        "ozon": OzonClient,
        "yandex_market": YandexMarketClient,
        "megamarket": MegamarketClient,
        "aliexpress": AliExpressClient,
        "avito": AvitoClient,
        "kazan_express": KazanExpressClient,
    }


def get_client(marketplace_id: str) -> "BaseMarketplaceClient | None":
    """Return a configured seller client, or None if unknown or not configured.

    Use for seller-API operations (import, stock updates) that require credentials.
    Returns None when is_configured()=False so callers skip unconfigured marketplaces.
    """
    cls = _registry().get(marketplace_id)
    if cls is None:
        return None
    client = cls()
    if not client.is_configured():
        return None
    return client


def get_monitoring_client(marketplace_id: str) -> "BaseMarketplaceClient | None":
    """Return any known client for price-monitoring, regardless of seller-token state.

    Use for search_prices() / public price monitoring flows.  Returns None only when
    the marketplace ID is completely unknown.  Each adapter decides whether its own
    search_prices() needs auth and raises MarketplaceClientError if it does.
    """
    cls = _registry().get(marketplace_id)
    if cls is None:
        return None
    return cls()


def configured_marketplace_ids() -> list[str]:
    """Return IDs of all currently configured marketplaces (seller credentials present)."""
    return [meta["id"] for meta in MARKETPLACE_META if get_client(meta["id"]) is not None]


def all_marketplace_ids() -> list[str]:
    """Return IDs of all known marketplaces regardless of configuration."""
    return [meta["id"] for meta in MARKETPLACE_META]


def all_clients() -> list["BaseMarketplaceClient"]:
    """Return instantiated clients for all configured marketplaces (seller credentials)."""
    return [c for c in (get_client(meta["id"]) for meta in MARKETPLACE_META) if c is not None]
