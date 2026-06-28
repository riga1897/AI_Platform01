"""Адаптер Мегамаркет Merchant API."""

from __future__ import annotations

import json

from electronics_network.config import app_settings
from marketplace_hub.clients.base import BaseMarketplaceClient, MarketplaceClientError


class MegamarketClientError(MarketplaceClientError):
    """Ошибка Мегамаркет Merchant API."""


class MegamarketClient(BaseMarketplaceClient):
    marketplace_id = "megamarket"
    marketplace_name = "Мегамаркет"

    _GOODS_URL = "https://api.megamarket.tech/api/merchant/v1/goods/list"
    _SEARCH_URL = "https://api.megamarket.tech/api/v1/catalog/product/search"

    def is_configured(self) -> bool:
        return bool(app_settings.megamarket_token)

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {app_settings.megamarket_token}"}

    def _parse_price(self, price_field: object) -> float:
        if isinstance(price_field, dict):
            return float(price_field.get("value") or 0)
        return float(price_field or 0)

    def get_seller_cards(
        self, limit: int = 100, cursor: str = ""
    ) -> tuple[list[dict], str]:
        if not self.is_configured():
            raise MegamarketClientError("MEGAMARKET_TOKEN не настроен")
        offset = 0
        if cursor and cursor.isdigit():
            offset = int(cursor)
        payload: dict = {"data": {"limit": limit, "offset": offset}}
        raw = self._http_post(
            self._GOODS_URL,
            json.dumps(payload).encode(),
            headers=self._auth_headers(),
        )
        items = ((raw.get("data") or {}).get("items")) or []
        result = []
        for item in items:
            result.append(
                {
                    "sku": str(item.get("offerId") or item.get("goodsId") or ""),
                    "name": item.get("title") or "",
                    "brand": item.get("brand") or "",
                    "price": self._parse_price(item.get("price")),
                    "stock": item.get("stock") or 0,
                    "url": item.get("url") or "",
                }
            )
        # Megamarket cursor: next offset as string; "" when page is not full.
        next_cursor = str(offset + len(items)) if len(items) == limit else ""
        return result, next_cursor

    def search_prices(self, query: str, limit: int = 20) -> list[dict]:
        payload: dict = {"data": {"text": query, "limit": limit}}
        raw = self._http_post(
            self._SEARCH_URL,
            json.dumps(payload).encode(),
        )
        items = ((raw.get("data") or {}).get("items")) or []
        result = []
        for item in items[:limit]:
            result.append(
                {
                    "sku": str(item.get("id") or item.get("offerId") or ""),
                    "name": item.get("title") or "",
                    "brand": item.get("brand") or "",
                    "price": self._parse_price(item.get("price")),
                    "price_original": None,
                    "rating": item.get("rating"),
                    "reviews_count": item.get("reviewsCount"),
                    "url": item.get("url") or "",
                }
            )
        return result
