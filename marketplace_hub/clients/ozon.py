"""Адаптер Ozon Seller API."""

from __future__ import annotations

import json

from electronics_network.config import app_settings
from marketplace_hub.clients.base import BaseMarketplaceClient, MarketplaceClientError


class OzonClientError(MarketplaceClientError):
    """Ошибка Ozon Seller API."""


class OzonClient(BaseMarketplaceClient):
    marketplace_id = "ozon"
    marketplace_name = "Ozon"

    #: Ozon search/analytics requires seller credentials — not a public endpoint.
    supports_public_search: bool = False  # type: ignore[assignment]

    _PRODUCTS_URL = "https://api-seller.ozon.ru/v3/product/list"
    _SEARCH_URL = "https://api-seller.ozon.ru/v1/analytics/search/products"

    def is_configured(self) -> bool:
        return bool(app_settings.ozon_client_id and app_settings.ozon_api_key)

    def _auth_headers(self) -> dict[str, str]:
        return {
            "Client-Id": app_settings.ozon_client_id,
            "Api-Key": app_settings.ozon_api_key,
        }

    def get_seller_cards(
        self, limit: int = 100, cursor: str = ""
    ) -> tuple[list[dict], str]:
        if not self.is_configured():
            raise OzonClientError("OZON_CLIENT_ID или OZON_API_KEY не настроен")
        payload: dict = {"filter": {}, "limit": limit}
        if cursor:
            payload["last_id"] = cursor
        raw = self._http_post(
            self._PRODUCTS_URL,
            json.dumps(payload).encode(),
            headers=self._auth_headers(),
        )
        result_block = raw.get("result") or {}
        items = result_block.get("items") or []
        result = []
        for item in items:
            offer_id = item.get("offer_id") or ""
            stocks = item.get("stocks")
            stock_qty = stocks.get("present", 0) if isinstance(stocks, dict) else 0
            result.append(
                {
                    "sku": str(item.get("product_id") or offer_id),
                    "name": offer_id,
                    "brand": "",
                    "price": 0,
                    "stock": stock_qty,
                    "url": f"https://www.ozon.ru/product/{item.get('product_id') or ''}",
                }
            )
        # Ozon cursor: last_id from result block; empty when no more pages.
        next_cursor = str(result_block.get("last_id") or "") if len(items) == limit else ""
        return result, next_cursor

    def search_prices(self, query: str, limit: int = 20) -> list[dict]:
        payload: dict = {"search_prompt": query, "limit": limit}
        raw = self._http_post(
            self._SEARCH_URL,
            json.dumps(payload).encode(),
            headers=self._auth_headers(),
        )
        items = ((raw.get("result") or {}).get("data")) or []
        result = []
        for item in items[:limit]:
            old_price = item.get("old_price") or 0
            result.append(
                {
                    "sku": str(item.get("sku_id") or item.get("item_id") or ""),
                    "name": item.get("name") or "",
                    "brand": item.get("brand") or "",
                    "price": float(item.get("price") or 0),
                    "price_original": float(old_price) or None,
                    "rating": item.get("rating"),
                    "reviews_count": item.get("reviews_count"),
                    "url": item.get("url") or "",
                }
            )
        return result
