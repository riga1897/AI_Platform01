"""
Тесты DRF-представлений хаба маркетплейсов.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from marketplace_hub.models import MarketplacePriceSnapshot, MarketplaceSyncLog
from network.models import UserProfile
from network.tests.factories import UserFactory

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _make_employee():
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.EMPLOYEE
    profile.save()
    return user


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def employee_user(db):
    return _make_employee()


@pytest.fixture
def emp_client(employee_user):
    c = APIClient()
    c.force_authenticate(user=employee_user)
    return c


# ---------------------------------------------------------------------------
# MarketplaceConfiguredView
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMarketplaceConfiguredView:
    def test_requires_auth(self):
        r = APIClient().get("/api/v1/marketplace/configured/")
        assert r.status_code == 401

    def test_employee_can_access(self, emp_client):
        r = emp_client.get("/api/v1/marketplace/configured/")
        assert r.status_code == 200

    def test_returns_all_7_marketplaces(self, emp_client):
        r = emp_client.get("/api/v1/marketplace/configured/")
        data = r.json()
        assert len(data) == 7
        ids = [d["marketplace_id"] for d in data]
        for mid in ["wb", "ozon", "yandex_market", "megamarket", "aliexpress", "avito", "kazan_express"]:
            assert mid in ids

    def test_response_has_required_fields(self, emp_client):
        r = emp_client.get("/api/v1/marketplace/configured/")
        for item in r.json():
            assert "marketplace_id" in item
            assert "name" in item
            assert "token_set" in item
            assert isinstance(item["token_set"], bool)

    def test_response_uses_token_set_not_is_configured(self, emp_client):
        r = emp_client.get("/api/v1/marketplace/configured/")
        for item in r.json():
            assert "is_configured" not in item
            assert "token_set" in item


# ---------------------------------------------------------------------------
# MarketplaceSyncLogViewSet
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMarketplaceSyncLogViewSet:
    def test_requires_auth(self):
        r = APIClient().get("/api/v1/marketplace/sync-logs/")
        assert r.status_code == 401

    def test_employee_can_list(self, emp_client):
        MarketplaceSyncLog.objects.create(marketplace="wb", status="success", imported_count=5)
        r = emp_client.get("/api/v1/marketplace/sync-logs/")
        assert r.status_code == 200
        assert r.json()["count"] >= 1

    def test_filter_by_marketplace(self, emp_client):
        MarketplaceSyncLog.objects.create(marketplace="wb", status="success")
        MarketplaceSyncLog.objects.create(marketplace="ozon", status="failed")
        r = emp_client.get("/api/v1/marketplace/sync-logs/?marketplace=wb")
        data = r.json()
        assert all(item["marketplace"] == "wb" for item in data["results"])

    def test_retrieve_single(self, emp_client):
        log = MarketplaceSyncLog.objects.create(marketplace="wb", status="success", imported_count=3)
        r = emp_client.get(f"/api/v1/marketplace/sync-logs/{log.id}/")
        assert r.status_code == 200
        assert r.json()["marketplace"] == "wb"
        assert r.json()["imported_count"] == 3

    def test_no_filter_returns_all(self, emp_client):
        MarketplaceSyncLog.objects.create(marketplace="wb", status="success")
        MarketplaceSyncLog.objects.create(marketplace="ozon", status="success")
        r = emp_client.get("/api/v1/marketplace/sync-logs/")
        assert r.json()["count"] >= 2


# ---------------------------------------------------------------------------
# MarketplacePriceSnapshotViewSet
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMarketplacePriceSnapshotViewSet:
    def test_requires_auth(self):
        r = APIClient().get("/api/v1/marketplace/price-snapshots/")
        assert r.status_code == 401

    def test_employee_can_list(self, emp_client):
        MarketplacePriceSnapshot.objects.create(
            marketplace="wb", sku="S1", name="P1", query="test", price=Decimal("100")
        )
        r = emp_client.get("/api/v1/marketplace/price-snapshots/")
        assert r.status_code == 200
        assert r.json()["count"] >= 1

    def test_filter_by_marketplace(self, emp_client):
        MarketplacePriceSnapshot.objects.create(marketplace="wb", sku="S1", name="P1", query="q", price=Decimal("100"))
        MarketplacePriceSnapshot.objects.create(
            marketplace="ozon", sku="S2", name="P2", query="q", price=Decimal("200")
        )
        r = emp_client.get("/api/v1/marketplace/price-snapshots/?marketplace=ozon")
        data = r.json()
        assert all(item["marketplace"] == "ozon" for item in data["results"])

    def test_filter_by_query_case_insensitive(self, emp_client):
        MarketplacePriceSnapshot.objects.create(
            marketplace="wb", sku="S1", name="P1", query="iPhone 15", price=Decimal("100")
        )
        MarketplacePriceSnapshot.objects.create(
            marketplace="wb", sku="S2", name="P2", query="Samsung Galaxy", price=Decimal("200")
        )
        r = emp_client.get("/api/v1/marketplace/price-snapshots/?query=iphone")
        data = r.json()
        assert data["count"] >= 1
        for item in data["results"]:
            assert "iphone" in item["query"].lower()

    def test_filter_by_date(self, emp_client):
        snap = MarketplacePriceSnapshot.objects.create(
            marketplace="wb", sku="D1", name="P1", query="q", price=Decimal("100")
        )
        today = snap.timestamp.date().isoformat()
        r = emp_client.get(f"/api/v1/marketplace/price-snapshots/?date={today}")
        assert r.status_code == 200
        assert r.json()["count"] >= 1
        r2 = emp_client.get("/api/v1/marketplace/price-snapshots/?date=1990-01-01")
        assert r2.json()["count"] == 0

    def test_retrieve_single(self, emp_client):
        snap = MarketplacePriceSnapshot.objects.create(
            marketplace="ozon", sku="X1", name="Prod", query="test", price=Decimal("500")
        )
        r = emp_client.get(f"/api/v1/marketplace/price-snapshots/{snap.id}/")
        assert r.status_code == 200
        assert r.json()["sku"] == "X1"


# ---------------------------------------------------------------------------
# MarketplaceImportView
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMarketplaceImportView:
    def test_requires_auth(self):
        r = APIClient().post("/api/v1/marketplace/import/", {}, format="json")
        assert r.status_code == 401

    def test_missing_marketplace_returns_400(self, emp_client):
        r = emp_client.post("/api/v1/marketplace/import/", {}, format="json")
        assert r.status_code == 400

    def test_empty_marketplace_returns_400(self, emp_client):
        r = emp_client.post("/api/v1/marketplace/import/", {"marketplace": ""}, format="json")
        assert r.status_code == 400

    def test_successful_import(self, emp_client, db):
        mock_log = MagicMock()
        mock_log.marketplace = "wb"
        mock_log.status = "success"
        mock_log.imported_count = 10
        mock_log.error_count = 0
        mock_log.message = ""
        mock_log.created_at = timezone.now()
        mock_log.id = 999
        with (
            patch("marketplace_hub.views.import_products", return_value=mock_log),
            patch("marketplace_hub.views.MarketplaceSyncLogSerializer") as mock_ser,
        ):
            mock_ser.return_value.data = {
                "id": 999,
                "marketplace": "wb",
                "status": "success",
                "imported_count": 10,
                "error_count": 0,
                "message": "",
            }
            r = emp_client.post(
                "/api/v1/marketplace/import/",
                {"marketplace": "wb", "limit": 10},
                format="json",
            )
        assert r.status_code == 200
        assert r.json()["status"] == "success"
        assert r.json()["imported_count"] == 10

    def test_default_limit_is_100(self, emp_client, db):
        captured: dict = {}
        mock_log = MagicMock()
        mock_log.marketplace = "ozon"
        mock_log.status = "failed"

        def fake_import(mid, limit=100):
            captured["limit"] = limit
            return mock_log

        with (
            patch("marketplace_hub.views.import_products", side_effect=fake_import),
            patch("marketplace_hub.views.MarketplaceSyncLogSerializer") as mock_ser,
        ):
            mock_ser.return_value.data = {"marketplace": "ozon", "status": "failed"}
            emp_client.post("/api/v1/marketplace/import/", {"marketplace": "ozon"}, format="json")
        assert captured["limit"] == 100

    def test_recent_import_returns_429(self, emp_client, db):
        MarketplaceSyncLog.objects.create(marketplace="wb", status="success", imported_count=5)
        r = emp_client.post(
            "/api/v1/marketplace/import/",
            {"marketplace": "wb"},
            format="json",
        )
        assert r.status_code == 429
        data = r.json()
        assert "detail" in data
        assert "log" in data
        assert data["log"]["marketplace"] == "wb"

    def test_recent_import_response_has_cached_log(self, emp_client, db):
        MarketplaceSyncLog.objects.create(marketplace="ozon", status="partial", imported_count=3, error_count=1)
        r = emp_client.post(
            "/api/v1/marketplace/import/",
            {"marketplace": "ozon"},
            format="json",
        )
        assert r.status_code == 429
        log_data = r.json()["log"]
        assert log_data["status"] == "partial"
        assert log_data["imported_count"] == 3
        assert log_data["error_count"] == 1

    def test_old_import_does_not_block(self, emp_client, db):
        old_log = MarketplaceSyncLog.objects.create(marketplace="wb", status="success")
        MarketplaceSyncLog.objects.filter(pk=old_log.pk).update(created_at=timezone.now() - timedelta(minutes=10))
        mock_log = MagicMock()
        mock_log.marketplace = "wb"
        mock_log.status = "success"
        mock_log.imported_count = 7
        with (
            patch("marketplace_hub.views.import_products", return_value=mock_log),
            patch("marketplace_hub.views.MarketplaceSyncLogSerializer") as mock_ser,
        ):
            mock_ser.return_value.data = {
                "marketplace": "wb",
                "status": "success",
                "imported_count": 7,
                "error_count": 0,
                "message": "",
            }
            r = emp_client.post(
                "/api/v1/marketplace/import/",
                {"marketplace": "wb"},
                format="json",
            )
        assert r.status_code == 200
        assert r.json()["imported_count"] == 7

    def test_rate_limit_is_per_marketplace(self, emp_client, db):
        MarketplaceSyncLog.objects.create(marketplace="wb", status="success")
        mock_log = MagicMock()
        mock_log.marketplace = "ozon"
        mock_log.status = "success"
        mock_log.imported_count = 4
        with (
            patch("marketplace_hub.views.import_products", return_value=mock_log),
            patch("marketplace_hub.views.MarketplaceSyncLogSerializer") as mock_ser,
        ):
            mock_ser.return_value.data = {
                "marketplace": "ozon",
                "status": "success",
                "imported_count": 4,
                "error_count": 0,
                "message": "",
            }
            r = emp_client.post(
                "/api/v1/marketplace/import/",
                {"marketplace": "ozon"},
                format="json",
            )
        assert r.status_code == 200
        assert r.json()["imported_count"] == 4

    def test_no_previous_import_proceeds_normally(self, emp_client, db):
        mock_log = MagicMock()
        mock_log.marketplace = "yandex_market"
        mock_log.status = "success"
        mock_log.imported_count = 15
        with (
            patch("marketplace_hub.views.import_products", return_value=mock_log),
            patch("marketplace_hub.views.MarketplaceSyncLogSerializer") as mock_ser,
        ):
            mock_ser.return_value.data = {
                "marketplace": "yandex_market",
                "status": "success",
                "imported_count": 15,
                "error_count": 0,
                "message": "",
            }
            r = emp_client.post(
                "/api/v1/marketplace/import/",
                {"marketplace": "yandex_market"},
                format="json",
            )
        assert r.status_code == 200
        assert r.json()["imported_count"] == 15


# ---------------------------------------------------------------------------
# MarketplaceStatusView
# ---------------------------------------------------------------------------


def _make_customer():
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.CUSTOMER
    profile.save()
    return user


@pytest.mark.django_db
class TestMarketplaceStatusView:
    URL = "/api/v1/marketplace/status/"

    def test_unauthenticated_returns_401(self):
        r = APIClient().get(self.URL)
        assert r.status_code == 401

    def test_non_employee_returns_403(self):
        customer = _make_customer()
        c = APIClient()
        c.force_authenticate(user=customer)
        r = c.get(self.URL)
        assert r.status_code == 403

    def test_returns_all_7_marketplaces(self, emp_client):
        with patch("marketplace_hub.views.get_client", return_value=None), \
             patch("marketplace_hub.views._ping_url", return_value=False):
            r = emp_client.get(self.URL)
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 7
        ids = [d["marketplace_id"] for d in data]
        for mid in ["wb", "ozon", "yandex_market", "megamarket", "aliexpress", "avito", "kazan_express"]:
            assert mid in ids

    def test_unconfigured_marketplace_fields(self, emp_client):
        with patch("marketplace_hub.views.get_client", return_value=None), \
             patch("marketplace_hub.views._ping_url", return_value=False):
            r = emp_client.get(self.URL)
        assert r.status_code == 200
        for item in r.json():
            assert item["configured"] is False
            assert item["reachable"] is None
            assert item["env_hint"] != ""

    def test_configured_marketplace_reachable_true(self, emp_client):
        mock_client = MagicMock()
        with patch("marketplace_hub.views.get_client", return_value=mock_client), \
             patch("marketplace_hub.views._ping_url", return_value=True):
            r = emp_client.get(self.URL)
        assert r.status_code == 200
        for item in r.json():
            assert item["configured"] is True
            assert item["reachable"] is True
            assert item["env_hint"] == ""

    def test_configured_marketplace_reachable_false(self, emp_client):
        mock_client = MagicMock()
        with patch("marketplace_hub.views.get_client", return_value=mock_client), \
             patch("marketplace_hub.views._ping_url", return_value=False):
            r = emp_client.get(self.URL)
        assert r.status_code == 200
        for item in r.json():
            assert item["configured"] is True
            assert item["reachable"] is False
            assert item["env_hint"] == ""

    def test_ping_is_not_called_for_unconfigured(self, emp_client):
        with patch("marketplace_hub.views.get_client", return_value=None) as _mock_gc, \
             patch("marketplace_hub.views._ping_url") as mock_ping:
            emp_client.get(self.URL)
        mock_ping.assert_not_called()

    def test_ping_is_called_for_configured(self, emp_client):
        mock_client = MagicMock()
        with patch("marketplace_hub.views.get_client", return_value=mock_client), \
             patch("marketplace_hub.views._ping_url", return_value=True) as mock_ping:
            emp_client.get(self.URL)
        assert mock_ping.call_count == 7

    def test_response_has_required_fields(self, emp_client):
        with patch("marketplace_hub.views.get_client", return_value=None), \
             patch("marketplace_hub.views._ping_url", return_value=False):
            r = emp_client.get(self.URL)
        for item in r.json():
            for field in ("marketplace_id", "name", "configured", "reachable", "env_hint"):
                assert field in item


# ---------------------------------------------------------------------------
# MarketplaceCheckPricesView
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMarketplaceCheckPricesView:
    def test_requires_auth(self):
        r = APIClient().post("/api/v1/marketplace/check-prices/", {}, format="json")
        assert r.status_code == 401

    def test_missing_query_returns_400(self, emp_client):
        r = emp_client.post(
            "/api/v1/marketplace/check-prices/",
            {"marketplace": "wb"},
            format="json",
        )
        assert r.status_code == 400

    def test_missing_marketplace_returns_400(self, emp_client):
        r = emp_client.post(
            "/api/v1/marketplace/check-prices/",
            {"query": "test"},
            format="json",
        )
        assert r.status_code == 400

    def test_both_missing_returns_400(self, emp_client):
        r = emp_client.post("/api/v1/marketplace/check-prices/", {}, format="json")
        assert r.status_code == 400

    def test_successful_check_returns_summary(self, emp_client, db):
        snaps = [
            MarketplacePriceSnapshot.objects.create(
                marketplace="wb", sku="S1", name="P1", query="phone", price=Decimal("1000")
            )
        ]
        with patch("marketplace_hub.views.check_prices", return_value=snaps):
            r = emp_client.post(
                "/api/v1/marketplace/check-prices/",
                {"marketplace": "wb", "query": "phone"},
                format="json",
            )
        assert r.status_code == 200
        data = r.json()
        assert data["marketplace"] == "wb"
        assert data["saved"] == 1

    def test_empty_results_returns_zero_saved(self, emp_client, db):
        with patch("marketplace_hub.views.check_prices", return_value=[]):
            r = emp_client.post(
                "/api/v1/marketplace/check-prices/",
                {"marketplace": "wb", "query": "nothing"},
                format="json",
            )
        assert r.status_code == 200
        assert r.json()["saved"] == 0

    def test_custom_limit_passed(self, emp_client, db):
        captured: dict = {}

        def fake_check(mid, query, limit=20):
            captured["limit"] = limit
            return []

        with patch("marketplace_hub.views.check_prices", side_effect=fake_check):
            emp_client.post(
                "/api/v1/marketplace/check-prices/",
                {"marketplace": "wb", "query": "test", "limit": 5},
                format="json",
            )
        assert captured["limit"] == 5


# ---------------------------------------------------------------------------
# MarketplaceStatusView — concurrency and resilience
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMarketplaceStatusViewConcurrency:
    """Tests for concurrent ping behaviour in MarketplaceStatusView."""

    def test_requires_auth(self):
        r = APIClient().get("/api/v1/marketplace/status/")
        assert r.status_code == 401

    def test_returns_all_7_marketplaces(self, emp_client):
        with patch("marketplace_hub.views._ping_url", return_value=True):
            r = emp_client.get("/api/v1/marketplace/status/")
        assert r.status_code == 200
        assert len(r.json()) == 7

    def test_response_preserves_marketplace_meta_order(self, emp_client):
        """Order of results must match MARKETPLACE_META regardless of future completion order."""
        from marketplace_hub.clients.registry import MARKETPLACE_META

        with patch("marketplace_hub.views._ping_url", return_value=True):
            r = emp_client.get("/api/v1/marketplace/status/")
        ids = [item["marketplace_id"] for item in r.json()]
        expected_ids = [meta["id"] for meta in MARKETPLACE_META]
        assert ids == expected_ids

    def test_response_has_required_fields(self, emp_client):
        with patch("marketplace_hub.views._ping_url", return_value=True):
            r = emp_client.get("/api/v1/marketplace/status/")
        for item in r.json():
            assert "marketplace_id" in item
            assert "name" in item
            assert "configured" in item
            assert "reachable" in item
            assert "env_hint" in item

    def test_unconfigured_marketplace_has_none_reachable(self, emp_client):
        """Marketplaces without credentials must not be pinged; reachable stays None."""
        with patch("marketplace_hub.views.get_client", return_value=None):
            r = emp_client.get("/api/v1/marketplace/status/")
        assert r.status_code == 200
        for item in r.json():
            assert item["reachable"] is None
            assert item["configured"] is False

    def test_ping_failure_does_not_crash_response(self, emp_client):
        """A ping that raises an exception must result in reachable=False, not a 500."""
        call_count = 0

        def flaky_ping(url: str) -> bool:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise OSError("simulated network error")
            return True

        mock_client = MagicMock()
        mock_client.is_configured.return_value = True

        with (
            patch("marketplace_hub.views.get_client", return_value=mock_client),
            patch("marketplace_hub.views._ping_url", side_effect=flaky_ping),
        ):
            r = emp_client.get("/api/v1/marketplace/status/")

        assert r.status_code == 200

    def test_ping_called_for_each_configured_marketplace(self, emp_client):
        """_ping_url must be invoked exactly once per configured marketplace."""
        ping_calls: list[str] = []

        def recording_ping(url: str) -> bool:
            ping_calls.append(url)
            return True

        mock_client = MagicMock()
        mock_client.is_configured.return_value = True

        with (
            patch("marketplace_hub.views.get_client", return_value=mock_client),
            patch("marketplace_hub.views._ping_url", side_effect=recording_ping),
        ):
            r = emp_client.get("/api/v1/marketplace/status/")

        assert r.status_code == 200
        assert len(ping_calls) == 7

    def test_mixed_configured_unconfigured(self, emp_client):
        """When only some marketplaces are configured only those get pinged."""

        configured_ids = {"wb", "ozon"}

        def selective_client(mid: str):
            if mid in configured_ids:
                m = MagicMock()
                m.is_configured.return_value = True
                return m
            return None

        ping_calls: list[str] = []

        def recording_ping(url: str) -> bool:
            ping_calls.append(url)
            return True

        with (
            patch("marketplace_hub.views.get_client", side_effect=selective_client),
            patch("marketplace_hub.views._ping_url", side_effect=recording_ping),
        ):
            r = emp_client.get("/api/v1/marketplace/status/")

        assert r.status_code == 200
        assert len(ping_calls) == len(configured_ids)
        data = r.json()
        for item in data:
            if item["marketplace_id"] in configured_ids:
                assert item["configured"] is True
                assert item["reachable"] is True
            else:
                assert item["configured"] is False
                assert item["reachable"] is None
