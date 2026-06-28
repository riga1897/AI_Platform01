"""Адаптер Wildberries Seller API."""

from __future__ import annotations

import json

from electronics_network.config import app_settings
from marketplace_hub.clients.base import BaseMarketplaceClient, MarketplaceClientError


class WBClientError(MarketplaceClientError):
    """Ошибка Wildberries API."""


class WildberriesClient(BaseMarketplaceClient):
    marketplace_id = "wb"
    marketplace_name = "Wildberries"

    _CARDS_URL = "https://suppliers-api.wildberries.ru/content/v2/get/cards/list"
    _SEARCH_URL = "https://search.wb.ru/exactmatch/ru/common/v5/search"

    def is_configured(self) -> bool:
        return bool(app_settings.wb_api_token)

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": app_settings.wb_api_token}

    def get_seller_cards(
        self, limit: int = 100, cursor: str = ""
    ) -> tuple[list[dict], str]:
        if not self.is_configured():
            raise WBClientError("WB_API_TOKEN не настроен")
        payload: dict = {
            "settings": {
                "cursor": {"limit": limit},
                "filter": {"withPhoto": -1},
            }
        }
        if cursor:
            payload["settings"]["cursor"]["updatedAt"] = cursor
        raw = self._http_post(
            self._CARDS_URL,
            json.dumps(payload).encode(),
            headers=self._auth_headers(),
        )
        cards_raw = raw.get("cards") or []
        result = []
        for c in cards_raw:
            sizes = c.get("sizes") or []
            price_info = sizes[0].get("price") or {} if sizes else {}
            total = price_info.get("total") or 0
            stock = sum((s.get("stocks") or 0) for s in sizes)
            nm_id = c.get("nmID") or c.get("vendorCode") or ""
            result.append(
                {
                    "sku": str(nm_id),
                    "name": c.get("title") or "",
                    "brand": c.get("brand") or "",
                    "price": total / 100,
                    "stock": stock,
                    "url": f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
                }
            )
        # WB cursor: updatedAt of last card; empty string when no more pages.
        next_cursor = ""
        if len(cards_raw) == limit:
            last = cards_raw[-1]
            next_cursor = str(last.get("updatedAt") or "")
        return result, next_cursor

    def search_prices(self, query: str, limit: int = 20) -> list[dict]:
        params: dict = {
            "query": query,
            "resultset": "catalog",
            "limit": limit,
            "sort": "popular",
            "page": 1,
        }
        raw = self._http_get(self._SEARCH_URL, params=params)
        products = ((raw.get("data") or {}).get("products")) or []
        result = []
        for p in products[:limit]:
            nm_id = p.get("id") or ""
            sizes = p.get("sizes") or []
            price_info = sizes[0].get("price") or {} if sizes else {}
            total = price_info.get("total") or 0
            basic = price_info.get("basic") or 0
            result.append(
                {
                    "sku": str(nm_id),
                    "name": p.get("name") or "",
                    "brand": p.get("brand") or "",
                    "price": total / 100,
                    "price_original": basic / 100 if basic else None,
                    "rating": p.get("rating"),
                    "reviews_count": p.get("feedbacks"),
                    "url": f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
                }
            )
        return result
