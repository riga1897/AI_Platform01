"""Адаптер Яндекс.Маркет Partner API."""

from __future__ import annotations

from electronics_network.config import app_settings
from marketplace_hub.clients.base import BaseMarketplaceClient, MarketplaceClientError


class YandexMarketClientError(MarketplaceClientError):
    """Ошибка Яндекс.Маркет Partner API."""


class YandexMarketClient(BaseMarketplaceClient):
    marketplace_id = "yandex_market"
    marketplace_name = "Яндекс.Маркет"

    #: Partner API models endpoint requires OAuth token.
    supports_public_search: bool = False  # type: ignore[assignment]

    _BASE_URL = "https://api.partner.market.yandex.ru"

    def is_configured(self) -> bool:
        return bool(
            app_settings.yandex_market_token and app_settings.yandex_market_campaign_id
        )

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {app_settings.yandex_market_token}"}

    def get_seller_cards(
        self, limit: int = 100, cursor: str = ""
    ) -> tuple[list[dict], str]:
        if not self.is_configured():
            raise YandexMarketClientError(
                "YANDEX_MARKET_TOKEN или YANDEX_MARKET_CAMPAIGN_ID не настроен"
            )
        campaign_id = app_settings.yandex_market_campaign_id
        params: dict = {"limit": limit}
        if cursor:
            params["page_token"] = cursor
        raw = self._http_get(
            f"{self._BASE_URL}/businesses/{campaign_id}/offer-mappings",
            headers=self._auth_headers(),
            params=params,
        )
        result_block = raw.get("result") or {}
        offers = result_block.get("offerMappings") or []
        result = []
        for o in offers:
            offer = o.get("offer") or {}
            basic_price = offer.get("basicPrice")
            price_val = (
                float(basic_price.get("value") or 0)
                if isinstance(basic_price, dict)
                else 0.0
            )
            result.append(
                {
                    "sku": offer.get("offerId") or "",
                    "name": offer.get("name") or "",
                    "brand": offer.get("vendor") or "",
                    "price": price_val,
                    "stock": 0,
                    "url": "",
                }
            )
        # YandexMarket cursor: opaque nextPageToken from API; "" when exhausted.
        paging = result_block.get("paging") or {}
        next_cursor = str(paging.get("nextPageToken") or "")
        return result, next_cursor

    def search_prices(self, query: str, limit: int = 20) -> list[dict]:
        params: dict = {"query": query, "pageSize": limit}
        raw = self._http_get(
            f"{self._BASE_URL}/models",
            headers=self._auth_headers(),
            params=params,
        )
        items = raw.get("models") or []
        result = []
        for item in items[:limit]:
            prices = item.get("prices") or {}
            min_price = prices.get("min")
            price_val = (
                float(min_price.get("value") or 0) if isinstance(min_price, dict) else 0.0
            )
            vendor = item.get("vendor")
            brand = vendor.get("name") or "" if isinstance(vendor, dict) else ""
            result.append(
                {
                    "sku": str(item.get("id") or ""),
                    "name": item.get("name") or "",
                    "brand": brand,
                    "price": price_val,
                    "price_original": None,
                    "rating": item.get("rating"),
                    "reviews_count": item.get("reviewCount"),
                    "url": item.get("link") or "",
                }
            )
        return result
