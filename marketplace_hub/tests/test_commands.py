"""
Тесты management-команд mp_import_products и mp_check_prices.
"""

from __future__ import annotations

from decimal import Decimal
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from marketplace_hub.models import MarketplacePriceSnapshot, MarketplaceSyncLog


# ---------------------------------------------------------------------------
# mp_import_products
# ---------------------------------------------------------------------------

@pytest.mark.django_db
class TestMpImportProductsCommand:
    def test_success_output(self, db):
        mock_log = MarketplaceSyncLog.objects.create(
            marketplace="wb", status="success", imported_count=5
        )
        with patch(
            "marketplace_hub.management.commands.mp_import_products.import_products",
            return_value=mock_log,
        ):
            out = StringIO()
            call_command("mp_import_products", "--marketplace", "wb", stdout=out)
        assert "5" in out.getvalue()

    def test_partial_output(self, db):
        mock_log = MarketplaceSyncLog.objects.create(
            marketplace="ozon", status="partial", imported_count=3, error_count=2
        )
        with patch(
            "marketplace_hub.management.commands.mp_import_products.import_products",
            return_value=mock_log,
        ):
            out = StringIO()
            call_command("mp_import_products", "--marketplace", "ozon", "--limit", "50", stdout=out)
        assert "3" in out.getvalue()

    def test_failure_raises_command_error(self, db):
        mock_log = MarketplaceSyncLog.objects.create(
            marketplace="wb", status="failed", message="API-токен не настроен"
        )
        with patch(
            "marketplace_hub.management.commands.mp_import_products.import_products",
            return_value=mock_log,
        ):
            with pytest.raises(CommandError, match="(?i)ошибк"):
                call_command("mp_import_products", "--marketplace", "wb")

    def test_invalid_marketplace_rejected(self):
        with pytest.raises((SystemExit, CommandError)):
            call_command("mp_import_products", "--marketplace", "nonexistent_mp")

    def test_passes_limit_argument(self, db):
        mock_log = MarketplaceSyncLog.objects.create(marketplace="wb", status="success", imported_count=0)
        captured: dict = {}

        def fake_import(mid, limit=100):
            captured["limit"] = limit
            return mock_log

        with patch(
            "marketplace_hub.management.commands.mp_import_products.import_products",
            side_effect=fake_import,
        ):
            call_command("mp_import_products", "--marketplace", "wb", "--limit", "42")
        assert captured["limit"] == 42

    def test_all_marketplace_runs_each(self, db):
        """--marketplace all вызывает import_products только для настроенных маркетплейсов."""
        from marketplace_hub.clients.registry import MARKETPLACE_META

        all_ids = [m["id"] for m in MARKETPLACE_META]
        mock_log = MarketplaceSyncLog.objects.create(marketplace="wb", status="success", imported_count=1)
        called_ids: list = []

        def fake_import(mid, limit=100):
            called_ids.append(mid)
            return mock_log

        with patch(
            "marketplace_hub.management.commands.mp_import_products.configured_marketplace_ids",
            return_value=all_ids,
        ):
            with patch(
                "marketplace_hub.management.commands.mp_import_products.import_products",
                side_effect=fake_import,
            ):
                out = StringIO()
                call_command("mp_import_products", "--marketplace", "all", stdout=out)

        assert called_ids == all_ids

    def test_all_marketplace_no_configured_shows_warning(self):
        """--marketplace all без настроенных маркетплейсов выводит предупреждение."""
        with patch(
            "marketplace_hub.management.commands.mp_import_products.configured_marketplace_ids",
            return_value=[],
        ):
            out = StringIO()
            call_command("mp_import_products", "--marketplace", "all", stdout=out)
        assert "нет" in out.getvalue().lower() or "настроен" in out.getvalue().lower()


# ---------------------------------------------------------------------------
# mp_check_prices
# ---------------------------------------------------------------------------

@pytest.mark.django_db
class TestMpCheckPricesCommand:
    def test_success_output(self, db):
        snaps = [
            MarketplacePriceSnapshot.objects.create(
                marketplace="wb",
                sku="S1",
                name="Phone 1 Long Name Here",
                query="phone",
                price=Decimal("1000"),
            )
        ]
        with patch(
            "marketplace_hub.management.commands.mp_check_prices.check_prices",
            return_value=snaps,
        ):
            out = StringIO()
            call_command("mp_check_prices", "--marketplace", "wb", "--query", "phone", stdout=out)
        output = out.getvalue()
        assert "1" in output

    def test_empty_results_shows_warning(self, db):
        with patch(
            "marketplace_hub.management.commands.mp_check_prices.check_prices",
            return_value=[],
        ):
            out = StringIO()
            call_command("mp_check_prices", "--marketplace", "wb", "--query", "nothing", stdout=out)
        output = out.getvalue().lower()
        assert "не настроен" in output or "нет" in output

    def test_invalid_marketplace_rejected(self):
        with pytest.raises((SystemExit, CommandError)):
            call_command("mp_check_prices", "--marketplace", "bad_mp", "--query", "q")

    def test_with_custom_limit(self, db):
        snaps = [
            MarketplacePriceSnapshot.objects.create(
                marketplace="ozon",
                sku=f"S{i}",
                name=f"P{i}",
                query="q",
                price=Decimal("100"),
            )
            for i in range(3)
        ]
        captured: dict = {}

        def fake_check(mid, query, limit=20):
            captured["limit"] = limit
            return snaps

        with patch(
            "marketplace_hub.management.commands.mp_check_prices.check_prices",
            side_effect=fake_check,
        ):
            call_command(
                "mp_check_prices", "--marketplace", "ozon", "--query", "test", "--limit", "5"
            )
        assert captured["limit"] == 5

    def test_missing_query_argument_rejected(self):
        with pytest.raises((SystemExit, CommandError)):
            call_command("mp_check_prices", "--marketplace", "wb")

    def test_all_marketplace_runs_each(self, db):
        """--marketplace all вызывает check_prices для всех известных маркетплейсов."""
        from marketplace_hub.clients.registry import MARKETPLACE_META

        all_ids = [m["id"] for m in MARKETPLACE_META]
        called_ids: list = []

        def fake_check(mid, query, limit=20):
            called_ids.append(mid)
            return []

        with patch(
            "marketplace_hub.management.commands.mp_check_prices.all_marketplace_ids",
            return_value=all_ids,
        ):
            with patch(
                "marketplace_hub.management.commands.mp_check_prices.check_prices",
                side_effect=fake_check,
            ):
                out = StringIO()
                call_command("mp_check_prices", "--marketplace", "all", "--query", "test", stdout=out)

        assert called_ids == all_ids
