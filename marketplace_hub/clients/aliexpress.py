"""Адаптер AliExpress Affiliate / DS API (HMAC-SHA256 подпись)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time

from electronics_network.config import app_settings
from marketplace_hub.clients.base import BaseMarketplaceClient, MarketplaceClientError


class AliExpressClientError(MarketplaceClientError):
    """Ошибка AliExpress API."""


class AliExpressClient(BaseMarketplaceClient):
    marketplace_id = "aliexpress"
    marketplace_name = "AliExpress"

    #: AliExpress affiliate search requires HMAC-signed credentials.
    supports_public_search: bool = False  # type: ignore[assignment]

    _API_URL = "https://api-sg.aliexpress.com/sync"

    def is_configured(self) -> bool:
        return bool(app_settings.aliexpress_app_key and app_settings.aliexpress_app_secret)

    def _sign(self, params: dict) -> str:
        sorted_str = "".join(f"{k}{v}" for k, v in sorted(params.items()))
        return hmac.new(
            app_settings.aliexpress_app_secret.encode(),
            sorted_str.encode(),
            hashlib.sha256,
        ).hexdigest().upper()

    def _call(self, method: str, api_params: dict) -> dict:
        params: dict = {
            "app_key": app_settings.aliexpress_app_key,
            "method": method,
            "timestamp": str(int(time.time() * 1000)),
            "sign_method": "sha256",
            "v": "2.0",
            **api_params,
        }
        params["sign"] = self._sign(params)
        return self._http_post(self._API_URL, json.dumps(params).encode())

    def get_seller_cards(
        self, limit: int = 100, cursor: str = ""
    ) -> tuple[list[dict], str]:
        if not self.is_configured():
            raise AliExpressClientError(
                "ALIEXPRESS_APP_KEY или ALIEXPRESS_APP_SECRET не настроен"
            )
        page_index = int(cursor) if cursor and cursor.isdigit() else 1
        raw = self._call(
            "aliexpress.ds.product.get",
            {"page_index": page_index, "page_size": limit},
        )
        key = "aliexpress_ds_product_get_response"
        items = (
            ((raw.get(key) or {}).get("result") or {}).get("products") or {}
        ).get("product") or []
        result = []
        for item in items:
            pid = item.get("product_id") or ""
            result.append(
                {
                    "sku": str(pid),
                    "name": item.get("subject") or "",
                    "brand": "",
                    "price": 0.0,
                    "stock": 0,
                    "url": f"https://www.aliexpress.com/item/{pid}.html",
                }
            )
        # AliExpress cursor: next page index; "" when page is not full.
        next_cursor = str(page_index + 1) if len(items) == limit else ""
        return result, next_cursor

    def search_prices(self, query: str, limit: int = 20) -> list[dict]:
        raw = self._call(
            "aliexpress.affiliate.product.query",
            {"keywords": query, "page_size": limit, "page_no": 1},
        )
        key = "aliexpress_affiliate_product_query_response"
        items = (
            (((raw.get(key) or {}).get("resp_result") or {}).get("result") or {})
            .get("products") or {}
        ).get("product") or []
        result = []
        for item in items[:limit]:
            rate_str = item.get("evaluate_rate") or ""
            rating: float | None = None
            if rate_str:
                try:
                    rating = float(rate_str.replace("%", "")) / 100
                except ValueError:
                    rating = None
            orig = item.get("original_price") or 0
            result.append(
                {
                    "sku": str(item.get("product_id") or ""),
                    "name": item.get("product_title") or "",
                    "brand": "",
                    "price": float(item.get("app_sale_price") or 0),
                    "price_original": float(orig) or None,
                    "rating": rating,
                    "reviews_count": None,
                    "url": item.get("product_detail_url") or "",
                }
            )
        return result
