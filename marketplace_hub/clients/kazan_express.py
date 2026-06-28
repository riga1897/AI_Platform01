"""Адаптер KazanExpress API."""

from __future__ import annotations

from electronics_network.config import app_settings
from marketplace_hub.clients.base import BaseMarketplaceClient, MarketplaceClientError


class KazanExpressClientError(MarketplaceClientError):
    """Ошибка KazanExpress API."""


class KazanExpressClient(BaseMarketplaceClient):
    marketplace_id = "kazan_express"
    marketplace_name = "KazanExpress"

    #: KazanExpress public search endpoint requires Bearer token.
    supports_public_search: bool = False  # type: ignore[assignment]

    _BASE_URL = "https://api.kazanexpress.ru/api"

    def is_configured(self) -> bool:
        return bool(app_settings.ke_api_token)

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {app_settings.ke_api_token}"}

    def get_seller_cards(
        self, limit: int = 100, cursor: str = ""
    ) -> tuple[list[dict], str]:
        if not self.is_configured():
            raise KazanExpressClientError("KE_API_TOKEN не настроен")
        page = 0
        if cursor:
            try:
                page = int(cursor)
            except ValueError:
                page = 0
        params: dict = {"size": limit, "page": page}
        raw = self._http_get(
            f"{self._BASE_URL}/seller/products",
            headers=self._auth_headers(),
            params=params,
        )
        items = ((raw.get("payload") or {}).get("products")) or raw.get("content") or []
        result = []
        for item in items:
            brand = item.get("brand")
            brand_name = brand.get("name") or "" if isinstance(brand, dict) else ""
            pid = item.get("id") or item.get("productId") or ""
            result.append(
                {
                    "sku": str(pid),
                    "name": item.get("title") or item.get("name") or "",
                    "brand": brand_name,
                    "price": float(item.get("sellPrice") or item.get("price") or 0),
                    "stock": item.get("ordersAmount") or 0,
                    "url": f"https://kazanexpress.ru/product/{pid}",
                }
            )
        # KazanExpress cursor: next 0-based page; "" when page is not full.
        next_cursor = str(page + 1) if len(items) == limit else ""
        return result, next_cursor

    def search_prices(self, query: str, limit: int = 20) -> list[dict]:
        params: dict = {"text": query, "size": limit, "page": 0, "shopId": 0}
        raw = self._http_get(
            f"{self._BASE_URL}/v2/main/search/product",
            headers=self._auth_headers(),
            params=params,
        )
        items = ((raw.get("payload") or {}).get("products")) or []
        result = []
        for item in items[:limit]:
            brand = item.get("brand")
            brand_name = brand.get("name") or "" if isinstance(brand, dict) else ""
            pid = item.get("productId") or item.get("id") or ""
            full_price = item.get("fullPrice") or 0
            result.append(
                {
                    "sku": str(pid),
                    "name": item.get("title") or "",
                    "brand": brand_name,
                    "price": float(item.get("sellPrice") or 0),
                    "price_original": float(full_price) or None,
                    "rating": item.get("rating"),
                    "reviews_count": item.get("reviewsAmount"),
                    "url": f"https://kazanexpress.ru/product/{pid}",
                }
            )
        return result
