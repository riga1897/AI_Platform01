"""
Тесты клиентов маркетплейсов.
Все HTTP-вызовы мокаются через unittest.mock.patch.
"""

from __future__ import annotations

import io
import json
from unittest.mock import MagicMock, patch

import pytest

from marketplace_hub.clients.aliexpress import AliExpressClient, AliExpressClientError
from marketplace_hub.clients.avito import AvitoClient, AvitoClientError
from marketplace_hub.clients.base import BaseMarketplaceClient, MarketplaceClientError
from marketplace_hub.clients.kazan_express import KazanExpressClient, KazanExpressClientError
from marketplace_hub.clients.megamarket import MegamarketClient, MegamarketClientError
from marketplace_hub.clients.ozon import OzonClient, OzonClientError
from marketplace_hub.clients.registry import (
    MARKETPLACE_META,
    all_clients,
    all_marketplace_ids,
    configured_marketplace_ids,
    get_client,
    get_monitoring_client,
)
from marketplace_hub.clients.wb import WBClientError, WildberriesClient
from marketplace_hub.clients.yandex_market import YandexMarketClient, YandexMarketClientError


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _mock_urlopen(data: dict) -> MagicMock:
    body = json.dumps(data).encode()
    cm = MagicMock()
    cm.__enter__ = lambda s: s
    cm.__exit__ = MagicMock(return_value=False)
    cm.read = MagicMock(return_value=body)
    return cm


class _ConcreteClient(BaseMarketplaceClient):
    """Minimal concrete subclass for testing base HTTP helpers."""

    marketplace_id = "test"
    marketplace_name = "Test"

    def is_configured(self) -> bool:
        return True

    def get_seller_cards(self, limit: int = 100, cursor: str = "") -> tuple[list[dict], str]:
        return [], ""

    def search_prices(self, query: str, limit: int = 20) -> list[dict]:
        return []


# ---------------------------------------------------------------------------
# MarketplaceClientError
# ---------------------------------------------------------------------------

class TestMarketplaceClientError:
    def test_is_exception(self):
        err = MarketplaceClientError("fail")
        assert isinstance(err, Exception)
        assert str(err) == "fail"


# ---------------------------------------------------------------------------
# BaseMarketplaceClient HTTP helpers
# ---------------------------------------------------------------------------

class TestBaseClientHttpGet:
    def setup_method(self):
        self.client = _ConcreteClient()

    def test_success(self):
        with patch("urllib.request.urlopen", return_value=_mock_urlopen({"ok": True})):
            assert self.client._http_get("http://example.com") == {"ok": True}

    def test_with_params_encodes_query_string(self):
        captured: list[str] = []

        def fake_open(req, timeout=None):
            captured.append(req.full_url)
            return _mock_urlopen({})

        with patch("urllib.request.urlopen", fake_open):
            self.client._http_get("http://example.com/api", params={"q": "test", "p": 1})
        assert "q=test" in captured[0]

    def test_with_headers(self):
        with patch("urllib.request.urlopen", return_value=_mock_urlopen({})) as m:
            self.client._http_get("http://x.com", headers={"Authorization": "Bearer tok"})
        m.assert_called_once()

    def test_http_error_raises_client_error(self):
        import urllib.error

        exc = urllib.error.HTTPError("http://x.com", 429, "Too Many", {}, io.BytesIO(b"rate"))
        with patch("urllib.request.urlopen", side_effect=exc):
            with pytest.raises(MarketplaceClientError, match="HTTP 429"):
                self.client._http_get("http://x.com")

    def test_general_error_raises_client_error(self):
        with patch("urllib.request.urlopen", side_effect=ConnectionError("no route")):
            with pytest.raises(MarketplaceClientError, match="Запрос не выполнен"):
                self.client._http_get("http://x.com")


class TestBaseClientHttpPost:
    def setup_method(self):
        self.client = _ConcreteClient()

    def test_success(self):
        with patch("urllib.request.urlopen", return_value=_mock_urlopen({"created": True})):
            assert self.client._http_post("http://x.com", b"{}") == {"created": True}

    def test_with_extra_headers(self):
        with patch("urllib.request.urlopen", return_value=_mock_urlopen({})):
            result = self.client._http_post(
                "http://x.com", b"{}", headers={"Authorization": "Bearer tok"}
            )
        assert result == {}

    def test_http_error_raises_client_error(self):
        import urllib.error

        exc = urllib.error.HTTPError("http://x.com", 401, "Unauthorized", {}, io.BytesIO(b"nope"))
        with patch("urllib.request.urlopen", side_effect=exc):
            with pytest.raises(MarketplaceClientError, match="HTTP 401"):
                self.client._http_post("http://x.com", b"{}")

    def test_general_error_raises_client_error(self):
        with patch("urllib.request.urlopen", side_effect=TimeoutError("timeout")):
            with pytest.raises(MarketplaceClientError):
                self.client._http_post("http://x.com", b"{}")


# ---------------------------------------------------------------------------
# WildberriesClient
# ---------------------------------------------------------------------------

class TestWildberriesClient:
    def test_is_configured_false_when_no_token(self):
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = ""
            assert WildberriesClient().is_configured() is False

    def test_is_configured_true_when_token_set(self):
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = "test-token"
            assert WildberriesClient().is_configured() is True

    def test_get_seller_cards_parses_response(self):
        raw = {
            "cards": [
                {
                    "nmID": 123456,
                    "title": "Test Product",
                    "brand": "TestBrand",
                    "sizes": [{"price": {"total": 9999}, "stocks": 5}],
                }
            ]
        }
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = WildberriesClient().get_seller_cards(limit=10)
        assert len(result) == 1
        assert result[0]["sku"] == "123456"
        assert result[0]["name"] == "Test Product"
        assert result[0]["price"] == pytest.approx(99.99)

    def test_get_seller_cards_with_cursor(self):
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({"cards": []})):
                result, _cursor = WildberriesClient().get_seller_cards(cursor="2024-01-01T00:00:00.000Z")
        assert result == []

    def test_get_seller_cards_empty_sizes(self):
        raw = {"cards": [{"nmID": 1, "title": "X", "brand": "Y", "sizes": []}]}
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = WildberriesClient().get_seller_cards()
        assert result[0]["price"] == 0

    def test_get_seller_cards_null_cards(self):
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({})):
                result, _cursor = WildberriesClient().get_seller_cards()
        assert result == []

    def test_search_prices_parses_response(self):
        raw = {
            "data": {
                "products": [
                    {
                        "id": 999,
                        "name": "iPhone 15",
                        "brand": "Apple",
                        "sizes": [{"price": {"total": 8000000, "basic": 9000000}}],
                        "rating": 4.8,
                        "feedbacks": 120,
                    }
                ]
            }
        }
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = WildberriesClient().search_prices("iPhone 15")
        assert len(result) == 1
        assert result[0]["sku"] == "999"
        assert result[0]["price"] == pytest.approx(80000.0)
        assert result[0]["price_original"] == pytest.approx(90000.0)
        assert result[0]["rating"] == 4.8

    def test_search_prices_empty(self):
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({"data": {"products": []}})):
                result = WildberriesClient().search_prices("no results")
        assert result == []

    def test_search_prices_null_data(self):
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({})):
                result = WildberriesClient().search_prices("test")
        assert result == []

    def test_search_prices_no_basic_price(self):
        raw = {
            "data": {
                "products": [{"id": 1, "name": "P", "brand": "B", "sizes": [{"price": {"total": 1000}}]}]
            }
        }
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = WildberriesClient().search_prices("p")
        assert result[0]["price_original"] is None


# ---------------------------------------------------------------------------
# OzonClient
# ---------------------------------------------------------------------------

class TestOzonClient:
    def test_is_configured_false(self):
        with patch("marketplace_hub.clients.ozon.app_settings") as ms:
            ms.ozon_client_id = ""
            ms.ozon_api_key = ""
            assert OzonClient().is_configured() is False

    def test_is_configured_true(self):
        with patch("marketplace_hub.clients.ozon.app_settings") as ms:
            ms.ozon_client_id = "123"
            ms.ozon_api_key = "key"
            assert OzonClient().is_configured() is True

    def test_get_seller_cards(self):
        raw = {
            "result": {
                "items": [
                    {"product_id": 42, "offer_id": "SKU-1", "stocks": {"present": 3}}
                ]
            }
        }
        with patch("marketplace_hub.clients.ozon.app_settings") as ms:
            ms.ozon_client_id = "cid"
            ms.ozon_api_key = "key"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = OzonClient().get_seller_cards()
        assert result[0]["sku"] == "42"
        assert result[0]["stock"] == 3

    def test_get_seller_cards_with_cursor(self):
        with patch("marketplace_hub.clients.ozon.app_settings") as ms:
            ms.ozon_client_id = "cid"
            ms.ozon_api_key = "key"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({"result": {"items": []}})):
                result, _cursor = OzonClient().get_seller_cards(cursor="abc123")
        assert result == []

    def test_get_seller_cards_non_dict_stocks(self):
        raw = {"result": {"items": [{"product_id": 1, "offer_id": "A", "stocks": None}]}}
        with patch("marketplace_hub.clients.ozon.app_settings") as ms:
            ms.ozon_client_id = "cid"
            ms.ozon_api_key = "key"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = OzonClient().get_seller_cards()
        assert result[0]["stock"] == 0

    def test_search_prices(self):
        raw = {
            "result": {
                "data": [
                    {
                        "sku_id": "101",
                        "name": "Product",
                        "brand": "B",
                        "price": 999,
                        "old_price": 1200,
                    }
                ]
            }
        }
        with patch("marketplace_hub.clients.ozon.app_settings") as ms:
            ms.ozon_client_id = "cid"
            ms.ozon_api_key = "key"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = OzonClient().search_prices("phone")
        assert result[0]["sku"] == "101"
        assert result[0]["price"] == 999

    def test_search_prices_zero_old_price(self):
        raw = {"result": {"data": [{"sku_id": "X", "name": "P", "price": 100, "old_price": 0}]}}
        with patch("marketplace_hub.clients.ozon.app_settings") as ms:
            ms.ozon_client_id = "cid"
            ms.ozon_api_key = "key"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = OzonClient().search_prices("test")
        assert result[0]["price_original"] is None


# ---------------------------------------------------------------------------
# YandexMarketClient
# ---------------------------------------------------------------------------

class TestYandexMarketClient:
    def test_is_configured_false(self):
        with patch("marketplace_hub.clients.yandex_market.app_settings") as ms:
            ms.yandex_market_token = ""
            ms.yandex_market_campaign_id = ""
            assert YandexMarketClient().is_configured() is False

    def test_is_configured_true(self):
        with patch("marketplace_hub.clients.yandex_market.app_settings") as ms:
            ms.yandex_market_token = "tok"
            ms.yandex_market_campaign_id = "cid"
            assert YandexMarketClient().is_configured() is True

    def test_get_seller_cards(self):
        raw = {
            "result": {
                "offerMappings": [
                    {
                        "offer": {
                            "offerId": "SKU-1",
                            "name": "P1",
                            "vendor": "V1",
                            "basicPrice": {"value": 500},
                        }
                    }
                ]
            }
        }
        with patch("marketplace_hub.clients.yandex_market.app_settings") as ms:
            ms.yandex_market_token = "tok"
            ms.yandex_market_campaign_id = "cid"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = YandexMarketClient().get_seller_cards()
        assert result[0]["sku"] == "SKU-1"
        assert result[0]["price"] == 500.0

    def test_get_seller_cards_no_basic_price(self):
        raw = {
            "result": {
                "offerMappings": [{"offer": {"offerId": "S1", "name": "P", "vendor": "V"}}]
            }
        }
        with patch("marketplace_hub.clients.yandex_market.app_settings") as ms:
            ms.yandex_market_token = "tok"
            ms.yandex_market_campaign_id = "cid"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = YandexMarketClient().get_seller_cards()
        assert result[0]["price"] == 0.0

    def test_get_seller_cards_with_cursor(self):
        with patch("marketplace_hub.clients.yandex_market.app_settings") as ms:
            ms.yandex_market_token = "tok"
            ms.yandex_market_campaign_id = "cid"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({"result": {"offerMappings": []}})):
                result, _cursor = YandexMarketClient().get_seller_cards(cursor="tok-abc")
        assert result == []

    def test_search_prices(self):
        raw = {
            "models": [
                {
                    "id": 7,
                    "name": "Model X",
                    "vendor": {"name": "Brand"},
                    "prices": {"min": {"value": 1000}},
                    "rating": 4.5,
                    "reviewCount": 10,
                    "link": "https://market.yandex.ru/model/7",
                }
            ]
        }
        with patch("marketplace_hub.clients.yandex_market.app_settings") as ms:
            ms.yandex_market_token = "tok"
            ms.yandex_market_campaign_id = "cid"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = YandexMarketClient().search_prices("model x")
        assert result[0]["sku"] == "7"
        assert result[0]["price"] == 1000.0

    def test_search_prices_non_dict_vendor(self):
        raw = {"models": [{"id": 5, "name": "P", "vendor": "BrandStr", "prices": {}, "rating": None}]}
        with patch("marketplace_hub.clients.yandex_market.app_settings") as ms:
            ms.yandex_market_token = "tok"
            ms.yandex_market_campaign_id = "cid"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = YandexMarketClient().search_prices("p")
        assert result[0]["brand"] == ""

    def test_search_prices_no_min_price(self):
        raw = {"models": [{"id": 3, "name": "P", "vendor": {"name": "B"}, "prices": {"min": None}}]}
        with patch("marketplace_hub.clients.yandex_market.app_settings") as ms:
            ms.yandex_market_token = "tok"
            ms.yandex_market_campaign_id = "cid"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = YandexMarketClient().search_prices("p")
        assert result[0]["price"] == 0.0


# ---------------------------------------------------------------------------
# MegamarketClient
# ---------------------------------------------------------------------------

class TestMegamarketClient:
    def test_is_configured_false(self):
        with patch("marketplace_hub.clients.megamarket.app_settings") as ms:
            ms.megamarket_token = ""
            assert MegamarketClient().is_configured() is False

    def test_is_configured_true(self):
        with patch("marketplace_hub.clients.megamarket.app_settings") as ms:
            ms.megamarket_token = "tok"
            assert MegamarketClient().is_configured() is True

    def test_get_seller_cards_dict_price(self):
        raw = {
            "data": {
                "items": [
                    {"offerId": "A1", "title": "Товар А", "brand": "Br", "price": {"value": 799}}
                ]
            }
        }
        with patch("marketplace_hub.clients.megamarket.app_settings") as ms:
            ms.megamarket_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = MegamarketClient().get_seller_cards()
        assert result[0]["sku"] == "A1"
        assert result[0]["price"] == 799.0

    def test_get_seller_cards_flat_price(self):
        raw = {"data": {"items": [{"offerId": "B2", "title": "B", "brand": "", "price": 500}]}}
        with patch("marketplace_hub.clients.megamarket.app_settings") as ms:
            ms.megamarket_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = MegamarketClient().get_seller_cards()
        assert result[0]["price"] == 500.0

    def test_get_seller_cards_with_cursor(self):
        with patch("marketplace_hub.clients.megamarket.app_settings") as ms:
            ms.megamarket_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({"data": {"items": []}})):
                result, _cursor = MegamarketClient().get_seller_cards(cursor="50")
        assert result == []

    def test_get_seller_cards_non_digit_cursor(self):
        with patch("marketplace_hub.clients.megamarket.app_settings") as ms:
            ms.megamarket_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({"data": {"items": []}})):
                result, _cursor = MegamarketClient().get_seller_cards(cursor="next-page-token")
        assert result == []

    def test_search_prices(self):
        raw = {"data": {"items": [{"id": "X1", "title": "Prod X", "price": {"value": 1500}}]}}
        with patch("marketplace_hub.clients.megamarket.app_settings") as ms:
            ms.megamarket_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = MegamarketClient().search_prices("prod")
        assert result[0]["sku"] == "X1"


# ---------------------------------------------------------------------------
# AliExpressClient
# ---------------------------------------------------------------------------

class TestAliExpressClient:
    def test_is_configured_false(self):
        with patch("marketplace_hub.clients.aliexpress.app_settings") as ms:
            ms.aliexpress_app_key = ""
            ms.aliexpress_app_secret = ""
            assert AliExpressClient().is_configured() is False

    def test_is_configured_true(self):
        with patch("marketplace_hub.clients.aliexpress.app_settings") as ms:
            ms.aliexpress_app_key = "key"
            ms.aliexpress_app_secret = "secret"
            assert AliExpressClient().is_configured() is True

    def test_sign_deterministic(self):
        with patch("marketplace_hub.clients.aliexpress.app_settings") as ms:
            ms.aliexpress_app_key = "key"
            ms.aliexpress_app_secret = "secret"
            c = AliExpressClient()
            params = {"a": "1", "b": "2"}
            assert c._sign(params) == c._sign(params)
            assert len(c._sign(params)) == 64

    def test_get_seller_cards(self):
        raw = {
            "aliexpress_ds_product_get_response": {
                "result": {
                    "products": {"product": [{"product_id": "111", "subject": "P1"}]}
                }
            }
        }
        with patch("marketplace_hub.clients.aliexpress.app_settings") as ms:
            ms.aliexpress_app_key = "key"
            ms.aliexpress_app_secret = "secret"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = AliExpressClient().get_seller_cards()
        assert result[0]["sku"] == "111"

    def test_get_seller_cards_empty(self):
        with patch("marketplace_hub.clients.aliexpress.app_settings") as ms:
            ms.aliexpress_app_key = "key"
            ms.aliexpress_app_secret = "secret"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({})):
                result, _cursor = AliExpressClient().get_seller_cards()
        assert result == []

    def test_search_prices_with_evaluate_rate(self):
        raw = {
            "aliexpress_affiliate_product_query_response": {
                "resp_result": {
                    "result": {
                        "products": {
                            "product": [
                                {
                                    "product_id": "222",
                                    "product_title": "P2",
                                    "app_sale_price": "9.99",
                                    "original_price": "19.99",
                                    "evaluate_rate": "95%",
                                    "product_detail_url": "https://aliexpress.com/item/222.html",
                                }
                            ]
                        }
                    }
                }
            }
        }
        with patch("marketplace_hub.clients.aliexpress.app_settings") as ms:
            ms.aliexpress_app_key = "key"
            ms.aliexpress_app_secret = "secret"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = AliExpressClient().search_prices("gadget")
        assert result[0]["sku"] == "222"
        assert result[0]["price"] == pytest.approx(9.99)
        assert result[0]["rating"] == pytest.approx(0.95)

    def test_search_prices_no_evaluate_rate(self):
        raw = {
            "aliexpress_affiliate_product_query_response": {
                "resp_result": {
                    "result": {
                        "products": {
                            "product": [
                                {"product_id": "333", "product_title": "P3", "app_sale_price": "5.0"}
                            ]
                        }
                    }
                }
            }
        }
        with patch("marketplace_hub.clients.aliexpress.app_settings") as ms:
            ms.aliexpress_app_key = "key"
            ms.aliexpress_app_secret = "secret"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = AliExpressClient().search_prices("test")
        assert result[0]["rating"] is None

    def test_search_prices_zero_original(self):
        raw = {
            "aliexpress_affiliate_product_query_response": {
                "resp_result": {
                    "result": {
                        "products": {
                            "product": [
                                {"product_id": "444", "product_title": "P4", "app_sale_price": "3.0", "original_price": "0"}
                            ]
                        }
                    }
                }
            }
        }
        with patch("marketplace_hub.clients.aliexpress.app_settings") as ms:
            ms.aliexpress_app_key = "key"
            ms.aliexpress_app_secret = "secret"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = AliExpressClient().search_prices("test")
        assert result[0]["price_original"] is None

    def test_search_prices_invalid_evaluate_rate(self):
        raw = {
            "aliexpress_affiliate_product_query_response": {
                "resp_result": {
                    "result": {
                        "products": {
                            "product": [{"product_id": "5", "product_title": "P", "app_sale_price": "1.0", "evaluate_rate": "N/A"}]
                        }
                    }
                }
            }
        }
        with patch("marketplace_hub.clients.aliexpress.app_settings") as ms:
            ms.aliexpress_app_key = "key"
            ms.aliexpress_app_secret = "secret"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = AliExpressClient().search_prices("test")
        assert result[0]["rating"] is None


# ---------------------------------------------------------------------------
# AvitoClient
# ---------------------------------------------------------------------------

class TestAvitoClient:
    def test_is_configured_false(self):
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = ""
            ms.avito_client_secret = ""
            assert AvitoClient().is_configured() is False

    def test_is_configured_true(self):
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            assert AvitoClient().is_configured() is True

    def _token_cm(self, token: str = "test-token-avito") -> MagicMock:
        body = json.dumps({"access_token": token}).encode()
        cm = MagicMock()
        cm.__enter__ = lambda s: s
        cm.__exit__ = MagicMock(return_value=False)
        cm.read = MagicMock(return_value=body)
        return cm

    def test_get_access_token_success(self):
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            with patch("urllib.request.urlopen", return_value=self._token_cm()):
                token = AvitoClient()._get_access_token()
        assert token == "test-token-avito"

    def test_get_access_token_missing_raises(self):
        body = json.dumps({}).encode()
        cm = MagicMock()
        cm.__enter__ = lambda s: s
        cm.__exit__ = MagicMock(return_value=False)
        cm.read = MagicMock(return_value=body)
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            with patch("urllib.request.urlopen", return_value=cm):
                with pytest.raises(MarketplaceClientError, match="access_token"):
                    AvitoClient()._get_access_token()

    def test_get_access_token_network_error_raises(self):
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            with patch("urllib.request.urlopen", side_effect=ConnectionError("fail")):
                with pytest.raises(MarketplaceClientError, match="Ошибка авторизации"):
                    AvitoClient()._get_access_token()

    def test_get_user_id_from_settings(self):
        """Если avito_user_id задан в настройках — API не вызывается."""
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "42"
            user_id = AvitoClient()._get_user_id("tok")
        assert user_id == 42

    def test_get_user_id_from_api(self):
        """Если avito_user_id не задан — вызывается /core/v1/accounts/self."""
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = ""
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({"id": 99})):
                user_id = AvitoClient()._get_user_id("tok")
        assert user_id == 99

    def test_get_user_id_missing_raises(self):
        """Если /self не возвращает id — бросается AvitoClientError."""
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = ""
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({})):
                with pytest.raises(AvitoClientError, match="user_id"):
                    AvitoClient()._get_user_id("tok")

    def test_get_autoload_item_ids_report_key(self):
        """Парсинг структуры {"report": {"items": [...]}}."""
        raw = {"report": {"items": [{"ad_id": 10}, {"ad_id": 20}]}}
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "1"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                ids = AvitoClient()._get_autoload_item_ids("tok", 1)
        assert ids == [10, 20]

    def test_get_autoload_item_ids_ads_fallback(self):
        """Парсинг структуры {"ads": [...]} (альтернативный формат)."""
        raw = {"ads": [{"item_id": 55}, {"item_id": 66}]}
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "1"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                ids = AvitoClient()._get_autoload_item_ids("tok", 1)
        assert ids == [55, 66]

    def test_get_autoload_item_ids_empty_logs(self):
        """Пустой отчёт → возвращает [] и не бросает исключение."""
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "1"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({})):
                ids = AvitoClient()._get_autoload_item_ids("tok", 1)
        assert ids == []

    def test_get_autoload_item_ids_404_temporarily_unavailable_returns_empty(self):
        """404 'temporarily unavailable' → возвращает [] вместо исключения."""
        import io as _io
        import urllib.error

        body = b'{"message":"This route is temporarily unavailable"}'
        exc = urllib.error.HTTPError(
            "https://api.avito.ru/autoload/v1/accounts/1/reports/last_report/",
            404,
            "Not Found",
            {},
            _io.BytesIO(body),
        )
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "1"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", side_effect=exc):
                ids = AvitoClient()._get_autoload_item_ids("tok", 1)
        assert ids == []

    def test_get_autoload_item_ids_404_logs_warning_with_details(self, caplog):
        """404 → WARNING содержит код ошибки, URL и тело ответа от Avito."""
        import io as _io
        import logging
        import urllib.error

        body = b'{"message":"This route is temporarily unavailable"}'
        exc = urllib.error.HTTPError(
            "https://api.avito.ru/autoload/v1/accounts/7/reports/last_report/",
            404,
            "Not Found",
            {},
            _io.BytesIO(body),
        )
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "7"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", side_effect=exc):
                with caplog.at_level(logging.WARNING, logger="marketplace_hub.clients.avito"):
                    AvitoClient()._get_autoload_item_ids("tok", 7)
        assert any(
            "HTTP 404" in r.message and "temporarily unavailable" in r.message
            for r in caplog.records
        ), f"Expected WARNING with HTTP 404 and error body, got: {caplog.records}"

    def test_get_autoload_item_ids_401_still_raises(self):
        """401 Unauthorized → исключение повторно бросается (ошибка учётных данных)."""
        import io as _io
        import urllib.error

        exc = urllib.error.HTTPError(
            "https://api.avito.ru/autoload/v1/accounts/1/reports/last_report/",
            401,
            "Unauthorized",
            {},
            _io.BytesIO(b'{"error":"unauthorized"}'),
        )
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "1"
            ms.avito_autoload_retry_attempts = 3
            with patch("urllib.request.urlopen", side_effect=exc):
                with pytest.raises(MarketplaceClientError, match="HTTP 401"):
                    AvitoClient()._get_autoload_item_ids("tok", 1)

    def test_get_autoload_item_ids_403_still_raises(self):
        """403 Forbidden → исключение повторно бросается (ошибка доступа)."""
        import io as _io
        import urllib.error

        exc = urllib.error.HTTPError(
            "https://api.avito.ru/autoload/v1/accounts/1/reports/last_report/",
            403,
            "Forbidden",
            {},
            _io.BytesIO(b'{"error":"forbidden"}'),
        )
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "1"
            ms.avito_autoload_retry_attempts = 3
            with patch("urllib.request.urlopen", side_effect=exc):
                with pytest.raises(MarketplaceClientError, match="HTTP 403"):
                    AvitoClient()._get_autoload_item_ids("tok", 1)

    def test_get_autoload_item_ids_retry_succeeds_on_second_attempt(self, caplog):
        """Первый запрос → 503, второй → успех: возвращает item_ids без WARNING."""
        import io as _io
        import logging
        import urllib.error

        exc_503 = urllib.error.HTTPError(
            "https://api.avito.ru/autoload/v1/accounts/1/reports/last_report/",
            503,
            "Service Unavailable",
            {},
            _io.BytesIO(b'{"message":"temporarily unavailable"}'),
        )
        success_body = json.dumps({"report": {"items": [{"ad_id": 42}]}}).encode()
        success_cm = MagicMock()
        success_cm.__enter__ = lambda s: s
        success_cm.__exit__ = MagicMock(return_value=False)
        success_cm.read = MagicMock(return_value=success_body)

        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "1"
            ms.avito_autoload_retry_attempts = 3
            with patch("urllib.request.urlopen", side_effect=[exc_503, success_cm]):
                with patch("time.sleep") as mock_sleep:
                    with caplog.at_level(logging.WARNING, logger="marketplace_hub.clients.avito"):
                        ids = AvitoClient()._get_autoload_item_ids("tok", 1)

        assert ids == [42]
        mock_sleep.assert_called_once_with(1)
        assert not any(r.levelno >= logging.WARNING for r in caplog.records), \
            "No WARNING should be emitted when retry succeeds"

    def test_get_autoload_item_ids_retry_exhausted_returns_empty(self, caplog):
        """Все 3 попытки — 503: возвращает [] и логирует WARNING один раз."""
        import io as _io
        import logging
        import urllib.error

        def make_503():
            return urllib.error.HTTPError(
                "https://api.avito.ru/autoload/v1/accounts/5/reports/last_report/",
                503,
                "Service Unavailable",
                {},
                _io.BytesIO(b'{"message":"temporarily unavailable"}'),
            )

        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "5"
            ms.avito_autoload_retry_attempts = 3
            with patch("urllib.request.urlopen", side_effect=[make_503(), make_503(), make_503()]):
                with patch("time.sleep"):
                    with caplog.at_level(logging.WARNING, logger="marketplace_hub.clients.avito"):
                        ids = AvitoClient()._get_autoload_item_ids("tok", 5)

        assert ids == []
        warning_records = [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert len(warning_records) == 1, f"Expected exactly 1 WARNING, got: {warning_records}"
        assert "3" in warning_records[0].message or "попыт" in warning_records[0].message

    def test_get_autoload_item_ids_no_retry_on_401(self):
        """401 → немедленное исключение, time.sleep не вызывается."""
        import io as _io
        import urllib.error

        exc = urllib.error.HTTPError(
            "https://api.avito.ru/autoload/v1/accounts/1/reports/last_report/",
            401,
            "Unauthorized",
            {},
            _io.BytesIO(b'{"error":"unauthorized"}'),
        )
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "1"
            ms.avito_autoload_retry_attempts = 3
            with patch("urllib.request.urlopen", side_effect=exc):
                with patch("time.sleep") as mock_sleep:
                    with pytest.raises(MarketplaceClientError, match="HTTP 401"):
                        AvitoClient()._get_autoload_item_ids("tok", 1)
        mock_sleep.assert_not_called()

    def test_get_autoload_item_ids_no_retry_on_403(self):
        """403 → немедленное исключение, time.sleep не вызывается."""
        import io as _io
        import urllib.error

        exc = urllib.error.HTTPError(
            "https://api.avito.ru/autoload/v1/accounts/1/reports/last_report/",
            403,
            "Forbidden",
            {},
            _io.BytesIO(b'{"error":"forbidden"}'),
        )
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "1"
            ms.avito_autoload_retry_attempts = 3
            with patch("urllib.request.urlopen", side_effect=exc):
                with patch("time.sleep") as mock_sleep:
                    with pytest.raises(MarketplaceClientError, match="HTTP 403"):
                        AvitoClient()._get_autoload_item_ids("tok", 1)
        mock_sleep.assert_not_called()

    def test_get_seller_cards_404_fallback_returns_empty(self):
        """get_seller_cards → 404 на отчёт → ([], '') без исключения."""
        import io as _io
        import urllib.error

        body = b'{"message":"This route is temporarily unavailable"}'
        http_404 = urllib.error.HTTPError(
            "https://api.avito.ru/autoload/v1/accounts/12345/reports/last_report/",
            404,
            "Not Found",
            {},
            _io.BytesIO(body),
        )
        calls = iter([self._token_cm(), http_404])
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "12345"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", side_effect=lambda *a, **kw: next(calls)):
                result, next_cursor = AvitoClient().get_seller_cards()
        assert result == []
        assert next_cursor == ""

    def test_get_seller_cards(self):
        """Полный цикл: токен → /self верификация → отчёт → детали товаров."""
        report_raw = {"report": {"items": [{"ad_id": 99}]}}
        items_raw = {"resources": [{"id": "99", "title": "Ad 99", "price": 50000, "url": "https://avito.ru/99"}]}
        calls = iter([self._token_cm(), _mock_urlopen({"id": 12345}), _mock_urlopen(report_raw), _mock_urlopen(items_raw)])
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "12345"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", side_effect=lambda *a, **kw: next(calls)):
                result, next_cursor = AvitoClient().get_seller_cards()
        assert len(result) == 1
        assert result[0]["sku"] == "99"
        assert result[0]["price"] == pytest.approx(500.0)
        assert next_cursor == ""

    def test_get_seller_cards_items_key_fallback(self):
        """Детали через ключ 'items' вместо 'resources'."""
        report_raw = {"report": {"items": [{"ad_id": 88}]}}
        items_raw = {"items": [{"id": "88", "title": "Ad 88", "price": 20000}]}
        calls = iter([self._token_cm(), _mock_urlopen({"id": 12345}), _mock_urlopen(report_raw), _mock_urlopen(items_raw)])
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "12345"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", side_effect=lambda *a, **kw: next(calls)):
                result, _cursor = AvitoClient().get_seller_cards()
        assert result[0]["sku"] == "88"

    def test_get_seller_cards_no_report(self):
        """Пустой отчёт автозагрузки → возвращает ([], '')."""
        calls = iter([self._token_cm(), _mock_urlopen({"id": 12345}), _mock_urlopen({})])
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "12345"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", side_effect=lambda *a, **kw: next(calls)):
                result, next_cursor = AvitoClient().get_seller_cards()
        assert result == []
        assert next_cursor == ""

    def test_get_seller_cards_with_cursor_offset(self):
        """cursor='1' → offset 1, берёт второй item_id.

        Поскольку кэш не заполнен (новый экземпляр клиента), /self вызывается
        один раз даже при пагинации.
        """
        report_raw = {"report": {"items": [{"ad_id": 10}, {"ad_id": 20}]}}
        items_raw = {"resources": [{"id": "20", "title": "Second", "price": 10000}]}
        calls = iter([self._token_cm(), _mock_urlopen({"id": 12345}), _mock_urlopen(report_raw), _mock_urlopen(items_raw)])
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "12345"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", side_effect=lambda *a, **kw: next(calls)):
                result, next_cursor = AvitoClient().get_seller_cards(limit=1, cursor="1")
        assert result[0]["sku"] == "20"
        assert next_cursor == ""

    def test_get_seller_cards_pagination_cursor(self):
        """Когда items больше limit — next_cursor содержит следующий offset."""
        report_raw = {"report": {"items": [{"ad_id": 1}, {"ad_id": 2}, {"ad_id": 3}]}}
        items_raw = {"resources": [{"id": "1", "title": "P1", "price": 1000}, {"id": "2", "title": "P2", "price": 2000}]}
        calls = iter([self._token_cm(), _mock_urlopen({"id": 12345}), _mock_urlopen(report_raw), _mock_urlopen(items_raw)])
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "12345"
            ms.avito_autoload_retry_attempts = 1
            with patch("urllib.request.urlopen", side_effect=lambda *a, **kw: next(calls)):
                result, next_cursor = AvitoClient().get_seller_cards(limit=2)
        assert len(result) == 2
        assert next_cursor == "2"

    def test_get_seller_cards_autoload_report_cached_across_pages(self):
        """Отчёт автозагрузки запрашивается один раз за сессию импорта.

        При пагинации (cursor != "") повторный вызов _get_autoload_item_ids
        не производится: используется кэшированный список item_ids.
        """

        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "12345"
            client = AvitoClient()

            with patch.object(client, "_get_access_token", return_value="tok"), \
                 patch.object(client, "_get_user_id", return_value=12345) as mock_user_id, \
                 patch.object(client, "_get_autoload_item_ids", return_value=[1, 2, 3]) as mock_report, \
                 patch.object(client, "_fetch_items_by_ids", side_effect=[
                     [{"sku": "1", "name": "P1", "brand": "", "price": 10.0, "stock": 1, "url": ""}],
                     [{"sku": "3", "name": "P3", "brand": "", "price": 30.0, "stock": 1, "url": ""}],
                 ]):
                result1, cursor1 = client.get_seller_cards(limit=2, cursor="")
                result2, cursor2 = client.get_seller_cards(limit=2, cursor=cursor1)

        assert len(result1) == 1
        assert cursor1 == "2"
        assert len(result2) == 1
        assert cursor2 == ""
        mock_report.assert_called_once()
        mock_user_id.assert_called_once()

    def test_get_seller_cards_autoload_report_refreshed_on_new_session(self):
        """При новом вызове с cursor='' кэш сбрасывается и отчёт запрашивается заново."""
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = "12345"
            client = AvitoClient()

            with patch.object(client, "_get_access_token", return_value="tok"), \
                 patch.object(client, "_get_user_id", return_value=12345), \
                 patch.object(client, "_get_autoload_item_ids", return_value=[]) as mock_report:
                client.get_seller_cards(limit=10, cursor="")
                client.get_seller_cards(limit=10, cursor="")

        assert mock_report.call_count == 2

    def test_search_prices(self):
        calls = iter([
            self._token_cm(),
            _mock_urlopen({"items": [{"id": "77", "title": "iPhone", "price": 60000, "url": "https://avito.ru/77"}]}),
        ])
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = "cid"
            ms.avito_client_secret = "sec"
            ms.avito_user_id = ""
            with patch("urllib.request.urlopen", side_effect=lambda *a, **kw: next(calls)):
                result = AvitoClient().search_prices("iPhone")
        assert result[0]["sku"] == "77"
        assert result[0]["price"] == pytest.approx(600.0)


# ---------------------------------------------------------------------------
# KazanExpressClient
# ---------------------------------------------------------------------------

class TestKazanExpressClient:
    def test_is_configured_false(self):
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = ""
            assert KazanExpressClient().is_configured() is False

    def test_is_configured_true(self):
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = "tok"
            assert KazanExpressClient().is_configured() is True

    def test_get_seller_cards_payload(self):
        raw = {"payload": {"products": [{"id": 10, "title": "KE Prod", "sellPrice": 399.0}]}}
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = KazanExpressClient().get_seller_cards()
        assert result[0]["sku"] == "10"
        assert result[0]["price"] == 399.0

    def test_get_seller_cards_content_fallback(self):
        raw = {"content": [{"id": 20, "name": "P2", "price": 100.0}]}
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = KazanExpressClient().get_seller_cards()
        assert result[0]["sku"] == "20"

    def test_get_seller_cards_with_cursor_valid(self):
        raw = {"content": []}
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = KazanExpressClient().get_seller_cards(cursor="2")
        assert result == []

    def test_get_seller_cards_with_cursor_invalid(self):
        raw = {"content": []}
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = KazanExpressClient().get_seller_cards(cursor="abc")
        assert result == []

    def test_get_seller_cards_dict_brand(self):
        raw = {"payload": {"products": [{"id": 30, "title": "P", "sellPrice": 50.0, "brand": {"name": "BrandX"}}]}}
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result, _cursor = KazanExpressClient().get_seller_cards()
        assert result[0]["brand"] == "BrandX"

    def test_search_prices(self):
        raw = {
            "payload": {
                "products": [
                    {
                        "productId": 20,
                        "title": "KE Phone",
                        "sellPrice": 15000.0,
                        "fullPrice": 18000.0,
                        "rating": 4.7,
                        "reviewsAmount": 30,
                    }
                ]
            }
        }
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = KazanExpressClient().search_prices("phone")
        assert result[0]["sku"] == "20"
        assert result[0]["price"] == 15000.0
        assert result[0]["price_original"] == 18000.0
        assert result[0]["rating"] == 4.7

    def test_search_prices_zero_full_price(self):
        raw = {"payload": {"products": [{"productId": 1, "title": "P", "sellPrice": 100.0, "fullPrice": 0}]}}
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen(raw)):
                result = KazanExpressClient().search_prices("test")
        assert result[0]["price_original"] is None

    def test_search_prices_empty_payload(self):
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = "tok"
            with patch("urllib.request.urlopen", return_value=_mock_urlopen({"payload": {}})):
                result = KazanExpressClient().search_prices("nothing")
        assert result == []


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

class TestRegistry:
    def test_get_client_valid_when_configured(self):
        """get_client() returns an instance when is_configured=True."""
        with patch.object(WildberriesClient, "is_configured", return_value=True):
            client = get_client("wb")
        assert client is not None
        assert isinstance(client, WildberriesClient)

    def test_get_client_returns_none_when_not_configured(self):
        """get_client() returns None when is_configured=False."""
        with patch.object(WildberriesClient, "is_configured", return_value=False):
            result = get_client("wb")
        assert result is None

    def test_get_client_unknown_returns_none(self):
        assert get_client("unknown_marketplace") is None

    def test_all_clients_returns_only_configured(self):
        """all_clients() returns a list; only includes configured marketplaces."""
        with patch.object(WildberriesClient, "is_configured", return_value=True):
            with patch.object(OzonClient, "is_configured", return_value=False):
                clients = all_clients()
        wb_ids = [c.marketplace_id for c in clients]
        assert "wb" in wb_ids
        assert "ozon" not in wb_ids

    def test_get_monitoring_client_returns_instance_regardless_of_config(self):
        """get_monitoring_client() returns instance even when not configured."""
        with patch.object(WildberriesClient, "is_configured", return_value=False):
            client = get_monitoring_client("wb")
        assert client is not None
        assert isinstance(client, WildberriesClient)

    def test_get_monitoring_client_unknown_returns_none(self):
        assert get_monitoring_client("unknown_mp") is None

    def test_all_marketplace_ids_returns_all(self):
        ids = all_marketplace_ids()
        assert ids == [m["id"] for m in MARKETPLACE_META]

    def test_configured_marketplace_ids_respects_is_configured(self):
        with patch.object(WildberriesClient, "is_configured", return_value=True):
            with patch.object(OzonClient, "is_configured", return_value=False):
                ids = configured_marketplace_ids()
        assert "wb" in ids
        assert "ozon" not in ids

    def test_marketplace_meta_has_required_fields(self):
        for meta in MARKETPLACE_META:
            assert "id" in meta
            assert "name" in meta


class TestPerAdapterErrors:
    """Каждый адаптер должен поднимать специфическую ошибку при отсутствии токена."""

    def test_wb_raises_when_not_configured(self):
        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = ""
            with pytest.raises(WBClientError):
                WildberriesClient().get_seller_cards()

    def test_ozon_raises_when_not_configured(self):
        with patch("marketplace_hub.clients.ozon.app_settings") as ms:
            ms.ozon_client_id = ""
            ms.ozon_api_key = ""
            with pytest.raises(OzonClientError):
                OzonClient().get_seller_cards()

    def test_yandex_market_raises_when_not_configured(self):
        with patch("marketplace_hub.clients.yandex_market.app_settings") as ms:
            ms.yandex_market_token = ""
            ms.yandex_market_campaign_id = ""
            with pytest.raises(YandexMarketClientError):
                YandexMarketClient().get_seller_cards()

    def test_megamarket_raises_when_not_configured(self):
        with patch("marketplace_hub.clients.megamarket.app_settings") as ms:
            ms.megamarket_token = ""
            with pytest.raises(MegamarketClientError):
                MegamarketClient().get_seller_cards()

    def test_aliexpress_raises_when_not_configured(self):
        with patch("marketplace_hub.clients.aliexpress.app_settings") as ms:
            ms.aliexpress_app_key = ""
            ms.aliexpress_app_secret = ""
            with pytest.raises(AliExpressClientError):
                AliExpressClient().get_seller_cards()

    def test_avito_raises_when_not_configured(self):
        with patch("marketplace_hub.clients.avito.app_settings") as ms:
            ms.avito_client_id = ""
            ms.avito_client_secret = ""
            with pytest.raises(AvitoClientError):
                AvitoClient()._get_access_token()

    def test_kazan_express_raises_when_not_configured(self):
        with patch("marketplace_hub.clients.kazan_express.app_settings") as ms:
            ms.ke_api_token = ""
            with pytest.raises(KazanExpressClientError):
                KazanExpressClient().get_seller_cards()

    def test_per_adapter_errors_are_subclasses_of_base(self):
        assert issubclass(WBClientError, MarketplaceClientError)
        assert issubclass(OzonClientError, MarketplaceClientError)
        assert issubclass(YandexMarketClientError, MarketplaceClientError)
        assert issubclass(MegamarketClientError, MarketplaceClientError)
        assert issubclass(AliExpressClientError, MarketplaceClientError)
        assert issubclass(AvitoClientError, MarketplaceClientError)
        assert issubclass(KazanExpressClientError, MarketplaceClientError)

    def test_supports_public_search_attributes(self):
        """WB и Мегамаркет имеют публичный поиск; остальные требуют токен."""
        from marketplace_hub.clients.wb import WildberriesClient
        from marketplace_hub.clients.megamarket import MegamarketClient
        from marketplace_hub.clients.ozon import OzonClient
        from marketplace_hub.clients.yandex_market import YandexMarketClient
        from marketplace_hub.clients.aliexpress import AliExpressClient
        from marketplace_hub.clients.avito import AvitoClient
        from marketplace_hub.clients.kazan_express import KazanExpressClient

        assert WildberriesClient.supports_public_search is True
        assert MegamarketClient.supports_public_search is True
        assert OzonClient.supports_public_search is False
        assert YandexMarketClient.supports_public_search is False
        assert AliExpressClient.supports_public_search is False
        assert AvitoClient.supports_public_search is False
        assert KazanExpressClient.supports_public_search is False
