"""
Тесты сервисов importer.py и price_monitor.py.
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from marketplace_hub.importer import import_products
from marketplace_hub.models import MarketplacePriceSnapshot, MarketplaceSyncLog
from marketplace_hub.price_monitor import check_prices

_PRICE_MONITOR_GET_CLIENT = "marketplace_hub.price_monitor.get_monitoring_client"
from network.tests.factories import FactoryNodeFactory


# ---------------------------------------------------------------------------
# import_products
# ---------------------------------------------------------------------------

@pytest.mark.django_db
class TestImportProducts:
    def test_unknown_marketplace_returns_failed_log(self):
        log = import_products("nonexistent_mp")
        assert log.status == "failed"
        assert "nonexistent_mp" in log.message

    def test_not_configured_returns_failed_log(self):
        with patch("marketplace_hub.importer.get_client", return_value=None):
            log = import_products("wb")
        assert log.status == "failed"
        assert "не настроен" in log.message.lower()

    def test_client_error_on_get_cards_returns_failed_log(self):
        from marketplace_hub.clients.base import MarketplaceClientError

        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.get_seller_cards.side_effect = MarketplaceClientError("timeout")
        with patch("marketplace_hub.importer.get_client", return_value=mock_client):
            log = import_products("wb")
        assert log.status == "failed"
        assert "timeout" in log.message

    def test_successful_import_creates_products(self, db):
        FactoryNodeFactory()
        cards = [
            {"sku": "SKU-001", "name": "Product One", "brand": "Brand", "price": 1000.0, "stock": 5},
            {"sku": "SKU-002", "name": "Product Two", "brand": "Brand", "price": 2000.0, "stock": 3},
        ]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.get_seller_cards.return_value = (cards, "")
        with patch("marketplace_hub.importer.get_client", return_value=mock_client):
            log = import_products("wb")
        assert log.status == "success"
        assert log.imported_count == 2
        assert log.error_count == 0

    def test_import_skips_empty_sku(self, db):
        FactoryNodeFactory()
        cards = [{"sku": "", "name": "No SKU", "brand": "", "price": 0, "stock": 0}]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.get_seller_cards.return_value = (cards, "")
        with patch("marketplace_hub.importer.get_client", return_value=mock_client):
            log = import_products("wb")
        assert log.error_count == 1
        assert log.imported_count == 0
        assert log.status == "failed"

    def test_import_no_network_node_returns_failed(self, db):
        cards = [{"sku": "SKU-X", "name": "Product X", "brand": "", "price": 100, "stock": 1}]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.get_seller_cards.return_value = (cards, "")
        with patch("marketplace_hub.importer.get_client", return_value=mock_client):
            log = import_products("wb")
        assert log.status == "failed"

    def test_import_handles_invalid_price(self, db):
        FactoryNodeFactory()
        cards = [{"sku": "SKU-P", "name": "P", "brand": "", "price": "not-a-price", "stock": 0}]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.get_seller_cards.return_value = (cards, "")
        with patch("marketplace_hub.importer.get_client", return_value=mock_client):
            log = import_products("wb")
        assert log.status == "success"
        assert log.imported_count == 1

    def test_import_upsert_existing_product(self, db):
        from datetime import date

        from network.models import Product

        node = FactoryNodeFactory()
        Product.objects.create(
            sku="DUP-001",
            name="Old Name",
            model="",
            release_date=date.today(),
            network_node=node,
        )
        cards = [{"sku": "DUP-001", "name": "New Name", "brand": "B", "price": 300, "stock": 1}]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.get_seller_cards.return_value = (cards, "")
        with patch("marketplace_hub.importer.get_client", return_value=mock_client):
            log = import_products("wb")
        assert log.status == "success"
        assert Product.objects.get(sku="DUP-001").name == "New Name"

    def test_import_partial_when_some_cards_fail(self, db):
        from network.models import Product

        FactoryNodeFactory()
        cards = [
            {"sku": "SKU-GOOD", "name": "Good", "brand": "", "price": 100, "stock": 1},
            {"sku": "SKU-BAD", "name": "Bad", "brand": "", "price": 200, "stock": 0},
        ]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.get_seller_cards.return_value = (cards, "")
        real_uoc = Product.objects.update_or_create

        def selective_uoc(**kwargs):
            if kwargs.get("sku") == "SKU-BAD":
                raise Exception("Simulated DB error")
            return real_uoc(**kwargs)

        with patch("marketplace_hub.importer.get_client", return_value=mock_client):
            with patch.object(Product.objects, "update_or_create", side_effect=selective_uoc):
                log = import_products("wb")
        assert log.status == "partial"
        assert log.imported_count == 1
        assert log.error_count == 1

    def test_import_pagination_multi_page(self, db):
        """import_products итерирует страницы пока next_cursor не пустой.

        Адаптер управляет курсором в своём формате (tuple contract).
        Оркестратор продолжает запрашивать следующую страницу, пока
        next_cursor != "", и останавливается при пустом курсоре.
        """
        FactoryNodeFactory()
        page_a = [
            {"sku": f"SKU-A{i}", "name": f"A{i}", "brand": "", "price": 10, "stock": 1}
            for i in range(100)
        ]
        page_b = [
            {"sku": f"SKU-B{i}", "name": f"B{i}", "brand": "", "price": 20, "stock": 1}
            for i in range(50)
        ]

        def fake_get_cards(limit=100, cursor=""):
            if cursor == "":
                return page_a[:limit], "page2-cursor"
            return page_b[:limit], ""

        mock_client = MagicMock()
        mock_client.get_seller_cards.side_effect = fake_get_cards
        with patch("marketplace_hub.importer.get_client", return_value=mock_client):
            log = import_products("wb", limit=200)

        assert mock_client.get_seller_cards.call_count == 2
        assert log.imported_count == 150
        assert log.status == "success"

    def test_import_factory_node_preferred(self, db):
        from network.tests.factories import RetailNetworkFactory

        RetailNetworkFactory()
        FactoryNodeFactory(name="Factory", email="f@t.com")
        cards = [{"sku": "SKU-NF", "name": "P", "brand": "", "price": 100, "stock": 1}]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.get_seller_cards.return_value = (cards, "")
        with patch("marketplace_hub.importer.get_client", return_value=mock_client):
            log = import_products("wb")
        assert log.status == "success"

    def test_avito_autoload_404_sets_warnings_field(self, db):
        """When _get_autoload_item_ids falls back due to HTTP 404, the ImportJob
        gets a non-empty warnings field explaining the outage."""
        from marketplace_hub.clients.avito import AvitoClient
        from marketplace_hub.clients.base import MarketplaceClientError

        client = AvitoClient.__new__(AvitoClient)
        client._cached_item_ids = None
        client.import_warning = None

        def fake_get_seller_cards(limit=100, cursor=""):
            client.import_warning = (
                "Авито: эндпоинт отчёта автозагрузки недоступен для user_id=123. "
                "Импортировано 0 товаров. Детали: HTTP 404"
            )
            return [], ""

        client.get_seller_cards = fake_get_seller_cards

        with patch("marketplace_hub.importer.get_client", return_value=client):
            log = import_products("avito")

        assert log.warnings != "", "warnings field must not be empty after autoload fallback"
        assert "автозагрузки" in log.warnings
        assert log.imported_count == 0

    def test_avito_autoload_fallback_warning_via_real_client_method(self, db):
        """_get_autoload_item_ids sets import_warning on the client instance
        when the autoload endpoint is unavailable (non-401/403 HTTP error)."""
        from marketplace_hub.clients.avito import AvitoClient
        from marketplace_hub.clients.base import MarketplaceClientError

        client = AvitoClient.__new__(AvitoClient)
        client._cached_item_ids = None
        client.import_warning = None

        with patch.object(
            AvitoClient,
            "_http_get",
            side_effect=MarketplaceClientError("HTTP 404: not found"),
        ):
            result = client._get_autoload_item_ids(token="tok", user_id=42)

        assert result == [], "fallback must return empty list"
        assert client.import_warning is not None
        assert "42" in client.import_warning
        assert "HTTP 404" in client.import_warning

    def test_avito_autoload_401_does_not_set_warning(self, db):
        """Authentication errors (401/403) are re-raised, not silenced."""
        from marketplace_hub.clients.avito import AvitoClient
        from marketplace_hub.clients.base import MarketplaceClientError

        client = AvitoClient.__new__(AvitoClient)
        client._cached_item_ids = None
        client.import_warning = None

        with patch.object(
            AvitoClient,
            "_http_get",
            side_effect=MarketplaceClientError("HTTP 401: Unauthorized"),
        ):
            with pytest.raises(MarketplaceClientError):
                client._get_autoload_item_ids(token="tok", user_id=99)

        assert client.import_warning is None, "import_warning must not be set for auth errors"

    def test_import_log_warnings_exposed_in_serializer(self, db):
        """MarketplaceSyncLogSerializer exposes the warnings field."""
        from marketplace_hub.serializers import MarketplaceSyncLogSerializer

        log = MarketplaceSyncLog.objects.create(
            marketplace="avito",
            status="failed",
            imported_count=0,
            error_count=0,
            message="",
            warnings="Авито: эндпоинт недоступен",
        )
        data = MarketplaceSyncLogSerializer(log).data
        assert "warnings" in data
        assert data["warnings"] == "Авито: эндпоинт недоступен"

    def test_import_log_warnings_empty_for_non_avito(self, db):
        """A successful non-Avito import has an empty warnings field."""
        FactoryNodeFactory()
        cards = [{"sku": "SKU-X", "name": "X", "brand": "", "price": 50, "stock": 1}]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.get_seller_cards.return_value = (cards, "")
        del mock_client.import_warning  # ensure attribute is absent

        with patch("marketplace_hub.importer.get_client", return_value=mock_client):
            log = import_products("wb")

        assert log.warnings == ""


# ---------------------------------------------------------------------------
# check_prices
# ---------------------------------------------------------------------------

@pytest.mark.django_db
class TestCheckPrices:
    def test_unknown_marketplace_returns_empty(self):
        result = check_prices("nonexistent", "query")
        assert result == []

    def test_search_prices_error_returns_empty(self):
        """Ошибка search_prices (напр. нет токена) возвращает пустой список."""
        from marketplace_hub.clients.base import MarketplaceClientError

        mock_client = MagicMock()
        mock_client.search_prices.side_effect = MarketplaceClientError("не настроен")
        with patch(_PRICE_MONITOR_GET_CLIENT, return_value=mock_client):
            result = check_prices("wb", "test")
        assert result == []

    def test_client_error_returns_empty(self):
        from marketplace_hub.clients.base import MarketplaceClientError

        mock_client = MagicMock()
        mock_client.search_prices.side_effect = MarketplaceClientError("timeout")
        with patch(_PRICE_MONITOR_GET_CLIENT, return_value=mock_client):
            result = check_prices("wb", "test")
        assert result == []

    def test_check_prices_does_not_require_is_configured(self):
        """check_prices не блокируется флагом is_configured — вызов search_prices происходит всегда."""
        mock_client = MagicMock()
        mock_client.is_configured.return_value = False
        mock_client.search_prices.return_value = []
        with patch(_PRICE_MONITOR_GET_CLIENT, return_value=mock_client):
            result = check_prices("wb", "test")
        mock_client.search_prices.assert_called_once()
        assert result == []

    def test_creates_snapshots(self, db):
        items = [
            {
                "sku": "P1",
                "name": "Phone 1",
                "brand": "Apple",
                "price": 79990.0,
                "price_original": 89990.0,
                "rating": 4.9,
                "reviews_count": 200,
                "url": "https://wb.ru/1",
            },
            {
                "sku": "P2",
                "name": "Phone 2",
                "brand": "Samsung",
                "price": 49990.0,
                "price_original": None,
                "rating": None,
                "reviews_count": None,
                "url": "",
            },
        ]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.search_prices.return_value = items
        with patch(_PRICE_MONITOR_GET_CLIENT, return_value=mock_client):
            result = check_prices("wb", "iPhone")
        assert len(result) == 2
        assert MarketplacePriceSnapshot.objects.count() == 2
        snap = MarketplacePriceSnapshot.objects.get(sku="P1")
        assert snap.price == Decimal("79990.00")
        assert snap.price_original == Decimal("89990.00")
        assert snap.rating == 4.9
        assert snap.query == "iPhone"

    def test_handles_invalid_price(self, db):
        items = [
            {
                "sku": "X1",
                "name": "X",
                "brand": "",
                "price": "not-a-number",
                "price_original": None,
                "rating": None,
                "reviews_count": None,
                "url": "",
            }
        ]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.search_prices.return_value = items
        with patch(_PRICE_MONITOR_GET_CLIENT, return_value=mock_client):
            result = check_prices("wb", "test")
        assert result[0].price == Decimal("0.00")

    def test_handles_invalid_price_original(self, db):
        items = [
            {
                "sku": "X2",
                "name": "X",
                "brand": "",
                "price": 100.0,
                "price_original": "bad",
                "rating": None,
                "reviews_count": None,
                "url": "",
            }
        ]
        mock_client = MagicMock()
        mock_client.is_configured.return_value = True
        mock_client.search_prices.return_value = items
        with patch(_PRICE_MONITOR_GET_CLIENT, return_value=mock_client):
            result = check_prices("wb", "test")
        assert result[0].price_original is None

    def test_monitoring_works_without_seller_token(self, db):
        """check_prices работает даже если is_configured()=False (токен не нужен для публичного поиска)."""
        items = [
            {
                "sku": "PUB1",
                "name": "Public Product",
                "brand": "Brand",
                "price": 1000.0,
                "price_original": None,
                "rating": 4.5,
                "reviews_count": 100,
                "url": "https://wb.ru/pub1",
            }
        ]
        from marketplace_hub.clients.wb import WildberriesClient

        with patch("marketplace_hub.clients.wb.app_settings") as ms:
            ms.wb_api_token = ""
            with patch.object(WildberriesClient, "search_prices", return_value=items):
                with patch.object(WildberriesClient, "is_configured", return_value=False):
                    result = check_prices("wb", "public product")

        assert len(result) == 1
        assert result[0].sku == "PUB1"
