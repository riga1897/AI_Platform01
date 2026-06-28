"""Адаптер Avito API (OAuth2 Client Credentials)."""

from __future__ import annotations

import json
import logging
import time
import urllib.parse
import urllib.request

from electronics_network.config import app_settings
from marketplace_hub.clients.base import BaseMarketplaceClient, MarketplaceClientError

logger = logging.getLogger(__name__)


class AvitoClientError(MarketplaceClientError):
    """Ошибка Avito API."""


class AvitoClient(BaseMarketplaceClient):
    marketplace_id = "avito"
    marketplace_name = "Авито"

    #: Avito items API requires OAuth2 Client Credentials flow.
    supports_public_search: bool = False  # type: ignore[assignment]

    _TOKEN_URL = "https://api.avito.ru/token"
    _SELF_URL = "https://api.avito.ru/core/v1/accounts/self"
    _LAST_REPORT_URL = "https://api.avito.ru/autoload/v1/accounts/{user_id}/reports/last_report/"
    _ITEMS_URL = "https://api.avito.ru/core/v1/items"

    def __init__(self) -> None:
        super().__init__()
        #: Cached item_ids from the autoload report for the current import session.
        #: Reset when get_seller_cards() is called with cursor="" (first page).
        self._cached_item_ids: list[int] | None = None
        #: Warning message set when the autoload endpoint is unavailable and
        #: the import falls back to an empty result.  Readable by the caller
        #: (e.g. import_products) after get_seller_cards() returns.
        self.import_warning: str | None = None

    def is_configured(self) -> bool:
        return bool(app_settings.avito_client_id and app_settings.avito_client_secret)

    def _get_access_token(self) -> str:
        if not self.is_configured():
            raise AvitoClientError("AVITO_CLIENT_ID или AVITO_CLIENT_SECRET не настроен")
        data = urllib.parse.urlencode(
            {
                "grant_type": "client_credentials",
                "client_id": app_settings.avito_client_id,
                "client_secret": app_settings.avito_client_secret,
            }
        ).encode()
        req = urllib.request.Request(self._TOKEN_URL, data=data, method="POST")
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            with urllib.request.urlopen(req, timeout=self._DEFAULT_TIMEOUT) as resp:
                result = json.loads(resp.read())
                token: str = result.get("access_token") or ""
                if not token:
                    raise AvitoClientError("Не удалось получить access_token от Авито")
                return token
        except AvitoClientError:
            raise
        except Exception as exc:
            raise AvitoClientError(f"Ошибка авторизации Авито: {exc}") from exc

    def _get_user_id(self, token: str) -> int:
        """Получить user_id продавца.

        Если в настройках задан AVITO_USER_ID — возвращает его, но предварительно
        сверяет с реальным аккаунтом через GET /core/v1/accounts/self.
        Несовпадение логируется как WARNING (импорт не прерывается).
        Если AVITO_USER_ID не задан — user_id берётся из того же /self-вызова.
        """
        configured_id = int(app_settings.avito_user_id) if app_settings.avito_user_id else None
        try:
            raw = self._http_get(
                self._SELF_URL,
                headers={"Authorization": f"Bearer {token}"},
            )
        except MarketplaceClientError as exc:
            if configured_id is not None:
                logger.warning(
                    "Авито: не удалось проверить AVITO_USER_ID=%s через /self (%s). "
                    "Импорт продолжится с настроенным значением.",
                    configured_id,
                    exc,
                )
                return configured_id
            raise
        actual_id_raw = raw.get("id")
        if not actual_id_raw:
            if configured_id is not None:
                logger.warning(
                    "Авито: /self ответил без поля id — не удалось проверить AVITO_USER_ID=%s. "
                    "Импорт продолжится с настроенным значением.",
                    configured_id,
                )
                return configured_id
            raise AvitoClientError("Не удалось получить user_id от Авито (/core/v1/accounts/self)")
        actual_id = int(actual_id_raw)
        if configured_id is not None:
            if configured_id != actual_id:
                logger.warning(
                    "Авито: AVITO_USER_ID=%s не совпадает с реальным аккаунтом (user_id=%s). "
                    "Проверьте настройку AVITO_USER_ID — импорт может вернуть пустой результат.",
                    configured_id,
                    actual_id,
                )
            else:
                logger.debug(
                    "Авито: AVITO_USER_ID=%s подтверждён через /self.",
                    configured_id,
                )
            return configured_id
        return actual_id

    def _get_autoload_item_ids(self, token: str, user_id: int) -> list[int]:
        """Получить список item_id из последнего отчёта автозагрузки.

        Endpoint: GET /autoload/v1/accounts/{user_id}/reports/last_report/
        Если отчёт пустой или отсутствует — логирует сообщение и возвращает [].
        Если эндпоинт временно недоступен (HTTP 404 и др.) — повторяет запрос
        до AVITO_AUTOLOAD_RETRY_ATTEMPTS раз с экспоненциальной паузой (1 с, 2 с, …),
        после чего логирует WARNING и возвращает [], не прерывая импорт.
        Ошибки аутентификации (401/403) повторно бросаются немедленно —
        они требуют вмешательства оператора и не поддаются ретраю.
        """
        url = self._LAST_REPORT_URL.format(user_id=user_id)
        max_attempts: int = max(1, app_settings.avito_autoload_retry_attempts)
        last_error: str = ""
        for attempt in range(max_attempts):
            try:
                raw = self._http_get(
                    url,
                    headers={"Authorization": f"Bearer {token}"},
                )
                break
            except MarketplaceClientError as exc:
                error_text = str(exc)
                if "HTTP 401" in error_text or "HTTP 403" in error_text:
                    raise
                last_error = error_text
                if attempt < max_attempts - 1:
                    sleep_seconds = 2**attempt
                    logger.debug(
                        "Авито: попытка %d/%d получить отчёт автозагрузки для user_id=%s завершилась ошибкой (%s). "
                        "Повтор через %d с.",
                        attempt + 1,
                        max_attempts,
                        user_id,
                        error_text,
                        sleep_seconds,
                    )
                    time.sleep(sleep_seconds)
        else:
            warning_msg = (
                f"Авито: эндпоинт отчёта автозагрузки недоступен для user_id={user_id} "
                f"после {max_attempts} попыток. Импортировано 0 товаров. Детали: {last_error}"
            )
            logger.warning(
                "Авито: эндпоинт отчёта автозагрузки недоступен для user_id=%s после %d попыток. "
                "Импорт пропущен. Детали: %s",
                user_id,
                max_attempts,
                last_error,
            )
            self.import_warning = warning_msg
            return []
        report = raw.get("report") or {}
        items = report.get("items") or raw.get("ads") or raw.get("items") or []
        if not items:
            logger.info(
                "Авито: отчёт автозагрузки пуст или отсутствует для user_id=%s. "
                "Импорт не выполнен. Убедитесь, что у аккаунта есть объявления с автозагрузкой.",
                user_id,
            )
            return []
        item_ids: list[int] = []
        for entry in items:
            ad_id = entry.get("ad_id") or entry.get("item_id") or entry.get("id")
            if ad_id:
                item_ids.append(int(ad_id))
        return item_ids

    def _fetch_items_by_ids(self, token: str, item_ids: list[int]) -> list[dict]:
        """Получить детали товаров по списку item_id через GET /core/v1/items?item_ids=..."""
        if not item_ids:
            return []
        params: dict = {"item_ids": ",".join(str(i) for i in item_ids)}
        raw = self._http_get(
            self._ITEMS_URL,
            headers={"Authorization": f"Bearer {token}"},
            params=params,
        )
        items = raw.get("resources") or raw.get("items") or []
        result = []
        for item in items:
            result.append(
                {
                    "sku": str(item.get("id") or ""),
                    "name": item.get("title") or "",
                    "brand": "",
                    "price": float(item.get("price") or 0) / 100,
                    "stock": 1,
                    "url": item.get("url") or "",
                }
            )
        return result

    def get_seller_cards(self, limit: int = 100, cursor: str = "") -> tuple[list[dict], str]:
        token = self._get_access_token()

        is_first_page = not cursor or not cursor.isdigit()
        if is_first_page or self._cached_item_ids is None:
            user_id = self._get_user_id(token)
            self._cached_item_ids = self._get_autoload_item_ids(token, user_id)

        all_item_ids = self._cached_item_ids

        if not all_item_ids:
            return [], ""

        offset = int(cursor) if cursor and cursor.isdigit() else 0
        batch_ids = all_item_ids[offset : offset + limit]

        if not batch_ids:
            return [], ""

        result = self._fetch_items_by_ids(token, batch_ids)

        next_offset = offset + len(batch_ids)
        next_cursor = str(next_offset) if next_offset < len(all_item_ids) else ""
        return result, next_cursor

    def search_prices(self, query: str, limit: int = 20) -> list[dict]:
        token = self._get_access_token()
        params: dict = {"q": query, "per_page": limit}
        raw = self._http_get(
            f"{self._ITEMS_URL}/search",
            headers={"Authorization": f"Bearer {token}"},
            params=params,
        )
        items = raw.get("items") or []
        result = []
        for item in items[:limit]:
            result.append(
                {
                    "sku": str(item.get("id") or ""),
                    "name": item.get("title") or "",
                    "brand": "",
                    "price": float(item.get("price") or 0) / 100,
                    "price_original": None,
                    "rating": None,
                    "reviews_count": None,
                    "url": item.get("url") or "",
                }
            )
        return result
