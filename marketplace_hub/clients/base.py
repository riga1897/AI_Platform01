"""
Базовый абстрактный клиент маркетплейса.

Подклассы реализуют is_configured(), get_seller_cards(), search_prices().
HTTP-транспорт через stdlib urllib (без внешних зависимостей).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from typing import ClassVar


class MarketplaceClientError(Exception):
    """Raised when an API call to a marketplace fails."""


class BaseMarketplaceClient(ABC):
    marketplace_id: ClassVar[str] = ""
    marketplace_name: ClassVar[str] = ""

    #: True if search_prices() uses a public (unauthenticated) endpoint.
    #: False means seller credentials are required for price monitoring.
    supports_public_search: ClassVar[bool] = True

    _DEFAULT_TIMEOUT: ClassVar[int] = 15

    def _http_get(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        params: dict | None = None,
    ) -> dict:
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, method="GET")
        if headers:
            for k, v in headers.items():
                req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=self._DEFAULT_TIMEOUT) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            raise MarketplaceClientError(
                f"HTTP {exc.code} от {url}: {exc.read()[:200]}"
            ) from exc
        except Exception as exc:
            raise MarketplaceClientError(f"Запрос не выполнен: {exc}") from exc

    def _http_post(
        self,
        url: str,
        data: bytes,
        headers: dict[str, str] | None = None,
    ) -> dict:
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        if headers:
            for k, v in headers.items():
                req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=self._DEFAULT_TIMEOUT) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            raise MarketplaceClientError(
                f"HTTP {exc.code} от {url}: {exc.read()[:200]}"
            ) from exc
        except Exception as exc:
            raise MarketplaceClientError(f"Запрос не выполнен: {exc}") from exc

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if the required API credentials are set."""

    @abstractmethod
    def get_seller_cards(
        self, limit: int = 100, cursor: str = ""
    ) -> tuple[list[dict], str]:
        """
        Fetch one page of product cards from the seller's catalog.

        Args:
            limit:  Maximum number of cards to return in this page.
            cursor: Opaque pagination token returned by the previous call.
                    Pass ``""`` (empty string) to start from the first page.

        Returns:
            A 2-tuple ``(cards, next_cursor)`` where:
            - ``cards`` is a list of dicts with keys
              ``sku, name, brand, price, stock, url``.
            - ``next_cursor`` is the token for the *next* page, or ``""``
              when the current page is the last one (no more data).

        Each adapter encodes its cursor in a format native to the underlying
        API (e.g. WB uses ``updatedAt`` timestamps, Ozon uses ``last_id``,
        YandexMarket uses opaque ``nextPageToken``, offset-based adapters use
        a stringified integer offset).  The orchestrator (``import_products``)
        treats the cursor as opaque and just passes it back verbatim.
        """

    @abstractmethod
    def search_prices(self, query: str, limit: int = 20) -> list[dict]:
        """
        Search for product prices on the marketplace.

        Returns list of dicts with keys:
            sku, name, brand, price, price_original, rating, reviews_count, url
        """
