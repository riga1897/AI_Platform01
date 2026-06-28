"""
Тесты Django admin для marketplace_hub.
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from marketplace_hub.admin import MarketplacePriceSnapshotAdmin, MarketplaceSyncLogAdmin
from marketplace_hub.models import MarketplacePriceSnapshot, MarketplaceSyncLog

User = get_user_model()


@pytest.fixture
def site():
    return AdminSite()


@pytest.mark.django_db
class TestMarketplaceSyncLogAdmin:
    def test_list_display(self, site):
        ma = MarketplaceSyncLogAdmin(MarketplaceSyncLog, site)
        assert "marketplace" in ma.list_display
        assert "status" in ma.list_display
        assert "imported_count" in ma.list_display

    def test_readonly_fields(self, site):
        ma = MarketplaceSyncLogAdmin(MarketplaceSyncLog, site)
        assert "message" in ma.readonly_fields

    def test_list_filter(self, site):
        ma = MarketplaceSyncLogAdmin(MarketplaceSyncLog, site)
        assert "marketplace" in ma.list_filter

    def test_str(self):
        log = MarketplaceSyncLog.objects.create(marketplace="wb", status="success")
        assert "wb" in str(log)
        assert "success" in str(log)


@pytest.mark.django_db
class TestMarketplacePriceSnapshotAdmin:
    def test_list_display(self, site):
        ma = MarketplacePriceSnapshotAdmin(MarketplacePriceSnapshot, site)
        assert "marketplace" in ma.list_display
        assert "price" in ma.list_display

    def test_search_fields(self, site):
        ma = MarketplacePriceSnapshotAdmin(MarketplacePriceSnapshot, site)
        assert "name" in ma.search_fields

    def test_readonly_fields(self, site):
        ma = MarketplacePriceSnapshotAdmin(MarketplacePriceSnapshot, site)
        assert "price" in ma.readonly_fields

    def test_str(self):
        snap = MarketplacePriceSnapshot(marketplace="ozon", sku="X1", price=Decimal("500"))
        assert "ozon" in str(snap)
        assert "X1" in str(snap)

    def test_recheck_prices_action_exists(self, site):
        ma = MarketplacePriceSnapshotAdmin(MarketplacePriceSnapshot, site)
        assert "recheck_prices" in ma.actions

    def test_recheck_prices_action_calls_check_prices(self, site):
        snap = MarketplacePriceSnapshot.objects.create(
            marketplace="wb", sku="T1", name="T", query="test_q", price=Decimal("100")
        )
        qs = MarketplacePriceSnapshot.objects.filter(pk=snap.pk)
        factory = RequestFactory()
        request = factory.post("/admin/")
        from django.contrib.messages.storage.cookie import CookieStorage
        request._messages = CookieStorage(request)

        ma = MarketplacePriceSnapshotAdmin(MarketplacePriceSnapshot, site)
        new_snap = MarketplacePriceSnapshot.objects.create(
            marketplace="wb", sku="NEW", name="New", query="test_q", price=Decimal("200")
        )
        with patch("marketplace_hub.admin.check_prices", return_value=[new_snap]) as mock_check:
            ma.recheck_prices(request, qs)
            mock_check.assert_called_once_with("wb", query="test_q")

    def test_recheck_prices_deduplicates_pairs(self, site):
        snap1 = MarketplacePriceSnapshot.objects.create(
            marketplace="ozon", sku="A", name="A", query="q1", price=Decimal("100")
        )
        snap2 = MarketplacePriceSnapshot.objects.create(
            marketplace="ozon", sku="B", name="B", query="q1", price=Decimal("200")
        )
        qs = MarketplacePriceSnapshot.objects.filter(pk__in=[snap1.pk, snap2.pk])
        factory = RequestFactory()
        request = factory.post("/admin/")
        from django.contrib.messages.storage.cookie import CookieStorage
        request._messages = CookieStorage(request)

        ma = MarketplacePriceSnapshotAdmin(MarketplacePriceSnapshot, site)
        with patch("marketplace_hub.admin.check_prices", return_value=[]) as mock_check:
            ma.recheck_prices(request, qs)
            assert mock_check.call_count == 1
