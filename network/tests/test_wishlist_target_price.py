"""
Тесты для функциональности вишлиста с целевой ценой.

Покрывает:
- target_price в CRUD API
- Изоляцию данных между пользователями
- Сервис обогащения из URL маркетплейса
- Celery-задачу проверки цен и отправки уведомлений
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from network.models import Wishlist, WishlistItem

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(username="tp_user", email="tp@test.com", password="pass123")


@pytest.fixture
def other_user(db):
    return User.objects.create_user(username="tp_other", email="tp_other@test.com", password="pass123")


@pytest.fixture
def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def wishlist(user):
    return Wishlist.objects.create(user=user)


@pytest.fixture
def item_with_target(wishlist):
    return WishlistItem.objects.create(
        wishlist=wishlist,
        name="iPhone 15",
        price=Decimal("89990"),
        target_price=Decimal("79000"),
        url="https://wildberries.ru/product/123",
    )


class TestTargetPriceAPI:
    def test_add_item_with_target_price(self, auth_client):
        resp = auth_client.post(
            reverse("wishlistitem-list"),
            {"name": "MacBook Air", "price": "129990", "target_price": "99000"},
            format="json",
        )
        assert resp.status_code == 201
        assert Decimal(resp.data["target_price"]) == Decimal("99000")

    def test_target_price_is_optional(self, auth_client):
        resp = auth_client.post(
            reverse("wishlistitem-list"),
            {"name": "Item without target"},
            format="json",
        )
        assert resp.status_code == 201
        assert resp.data["target_price"] is None

    def test_update_target_price(self, auth_client, wishlist):
        item = WishlistItem.objects.create(wishlist=wishlist, name="TV", price=Decimal("50000"))
        url = reverse("wishlistitem-detail", kwargs={"pk": item.pk})
        resp = auth_client.patch(url, {"target_price": "45000"}, format="json")
        assert resp.status_code == 200
        assert Decimal(resp.data["target_price"]) == Decimal("45000")

    def test_clear_target_price(self, auth_client, item_with_target):
        url = reverse("wishlistitem-detail", kwargs={"pk": item_with_target.pk})
        resp = auth_client.patch(url, {"target_price": None}, format="json")
        assert resp.status_code == 200
        assert resp.data["target_price"] is None

    def test_price_notified_at_is_readonly(self, auth_client, wishlist):
        item = WishlistItem.objects.create(wishlist=wishlist, name="Watch", target_price=Decimal("10000"))
        url = reverse("wishlistitem-detail", kwargs={"pk": item.pk})
        resp = auth_client.patch(url, {"price_notified_at": "2024-01-01T00:00:00Z"}, format="json")
        assert resp.status_code == 200
        assert resp.data["price_notified_at"] is None

    def test_target_price_returned_in_list(self, auth_client, wishlist):
        WishlistItem.objects.create(
            wishlist=wishlist,
            name="Samsung TV",
            price=Decimal("60000"),
            target_price=Decimal("50000"),
        )
        resp = auth_client.get(reverse("wishlistitem-list"))
        assert resp.status_code == 200
        assert len(resp.data) == 1
        assert Decimal(resp.data[0]["target_price"]) == Decimal("50000")

    def test_user_cannot_patch_other_users_item(self, other_user, item_with_target):
        other_client = APIClient()
        other_client.force_authenticate(user=other_user)
        url = reverse("wishlistitem-detail", kwargs={"pk": item_with_target.pk})
        resp = other_client.patch(url, {"target_price": "1000"}, format="json")
        assert resp.status_code == 404

    def test_user_cannot_delete_other_users_item(self, other_user, item_with_target):
        other_client = APIClient()
        other_client.force_authenticate(user=other_user)
        url = reverse("wishlistitem-detail", kwargs={"pk": item_with_target.pk})
        resp = other_client.delete(url)
        assert resp.status_code == 404


class TestMarketplaceUrlEnrichment:
    def test_detect_wildberries_url(self):
        from network.services.wishlist_enrich import detect_marketplace

        assert detect_marketplace("https://www.wildberries.ru/catalog/12345/detail.aspx") == "wb"

    def test_detect_ozon_url(self):
        from network.services.wishlist_enrich import detect_marketplace

        assert detect_marketplace("https://ozon.ru/product/iphone-15-123") == "ozon"

    def test_detect_megamarket_url(self):
        from network.services.wishlist_enrich import detect_marketplace

        assert detect_marketplace("https://megamarket.ru/catalog/details/iphone-600001745") == "megamarket"

    def test_detect_unknown_url_returns_none(self):
        from network.services.wishlist_enrich import detect_marketplace

        assert detect_marketplace("https://example.com/product/123") is None

    def test_detect_empty_url_returns_none(self):
        from network.services.wishlist_enrich import detect_marketplace

        assert detect_marketplace("") is None

    def test_enrich_returns_name_and_price_when_client_succeeds(self):
        from network.services.wishlist_enrich import enrich_from_marketplace_url

        mock_client = MagicMock()
        mock_client.search_prices.return_value = [
            {"name": "iPhone 15 Pro", "price": "89990"}
        ]
        with patch("marketplace_hub.clients.registry.get_monitoring_client", return_value=mock_client):
            result = enrich_from_marketplace_url(
                "https://wildberries.ru/catalog/iphone-pro/detail.aspx"
            )
        assert result["name"] == "iPhone 15 Pro"
        assert result["price"] == Decimal("89990")

    def test_enrich_returns_none_when_no_results(self):
        from network.services.wishlist_enrich import enrich_from_marketplace_url

        mock_client = MagicMock()
        mock_client.search_prices.return_value = []
        with patch("marketplace_hub.clients.registry.get_monitoring_client", return_value=mock_client):
            result = enrich_from_marketplace_url("https://wildberries.ru/catalog/product/detail.aspx")
        assert result["name"] is None
        assert result["price"] is None

    def test_enrich_returns_none_when_client_raises(self):
        from network.services.wishlist_enrich import enrich_from_marketplace_url

        mock_client = MagicMock()
        mock_client.search_prices.side_effect = Exception("Connection error")
        with patch("marketplace_hub.clients.registry.get_monitoring_client", return_value=mock_client):
            result = enrich_from_marketplace_url("https://wildberries.ru/catalog/product/detail.aspx")
        assert result["name"] is None
        assert result["price"] is None

    def test_enrich_returns_none_when_unknown_marketplace(self):
        from network.services.wishlist_enrich import enrich_from_marketplace_url

        result = enrich_from_marketplace_url("https://unknown-shop.com/product/123")
        assert result["name"] is None
        assert result["price"] is None

    def test_create_item_calls_enrich_on_marketplace_url(self, auth_client):
        mock_enrich = MagicMock(return_value={"name": "Enriched Name", "price": Decimal("12345")})
        with patch("network.services.wishlist_enrich.enrich_from_marketplace_url", mock_enrich):
            resp = auth_client.post(
                reverse("wishlistitem-list"),
                {"name": "My Item", "url": "https://wildberries.ru/catalog/item/detail.aspx"},
                format="json",
            )
        assert resp.status_code == 201


class TestCheckWishlistPricesTask:
    def test_notifies_when_price_at_or_below_target(self, user, wishlist, db):
        from network.tasks import check_wishlist_prices_task

        item = WishlistItem.objects.create(
            wishlist=wishlist,
            name="Headphones",
            price=Decimal("5000"),
            target_price=Decimal("6000"),
            status="WANT",
        )
        with patch("django.core.mail.send_mail", return_value=1) as mock_mail:
            result = check_wishlist_prices_task()
        mock_mail.assert_called_once()
        assert result["notified"] == 1
        assert result["checked"] >= 1
        item.refresh_from_db()
        assert item.price_notified_at is not None

    def test_does_not_notify_when_price_above_target(self, user, wishlist, db):
        from network.tasks import check_wishlist_prices_task

        WishlistItem.objects.create(
            wishlist=wishlist,
            name="Expensive item",
            price=Decimal("10000"),
            target_price=Decimal("5000"),
            status="WANT",
        )
        with patch("django.core.mail.send_mail") as mock_mail:
            result = check_wishlist_prices_task()
        mock_mail.assert_not_called()
        assert result["notified"] == 0

    def test_does_not_notify_if_no_target_price(self, user, wishlist, db):
        from network.tasks import check_wishlist_prices_task

        WishlistItem.objects.create(
            wishlist=wishlist,
            name="No target",
            price=Decimal("1000"),
            status="WANT",
        )
        with patch("django.core.mail.send_mail") as mock_mail:
            result = check_wishlist_prices_task()
        mock_mail.assert_not_called()
        assert result["notified"] == 0

    def test_does_not_notify_bought_items(self, user, wishlist, db):
        from network.tasks import check_wishlist_prices_task

        WishlistItem.objects.create(
            wishlist=wishlist,
            name="Already bought",
            price=Decimal("1000"),
            target_price=Decimal("2000"),
            status="BOUGHT",
        )
        with patch("django.core.mail.send_mail") as mock_mail:
            result = check_wishlist_prices_task()
        mock_mail.assert_not_called()

    def test_does_not_re_notify_within_cooldown(self, user, wishlist, db):
        from datetime import timedelta

        from django.utils import timezone

        from network.tasks import check_wishlist_prices_task

        recent = timezone.now() - timedelta(days=1)
        WishlistItem.objects.create(
            wishlist=wishlist,
            name="Recently notified",
            price=Decimal("5000"),
            target_price=Decimal("6000"),
            status="WANT",
            price_notified_at=recent,
        )
        with patch("django.core.mail.send_mail") as mock_mail:
            result = check_wishlist_prices_task()
        mock_mail.assert_not_called()
        assert result["notified"] == 0

    def test_re_notifies_after_cooldown_expires(self, user, wishlist, db):
        from datetime import timedelta

        from django.utils import timezone

        from network.tasks import check_wishlist_prices_task

        old_notification = timezone.now() - timedelta(days=10)
        WishlistItem.objects.create(
            wishlist=wishlist,
            name="Old notification",
            price=Decimal("5000"),
            target_price=Decimal("6000"),
            status="WANT",
            price_notified_at=old_notification,
        )
        with patch("django.core.mail.send_mail", return_value=1) as mock_mail:
            result = check_wishlist_prices_task()
        mock_mail.assert_called_once()
        assert result["notified"] == 1

    def test_does_not_notify_user_without_email(self, db):
        from network.tasks import check_wishlist_prices_task

        no_email_user = User.objects.create_user(username="noemail", email="", password="pass")
        wl = Wishlist.objects.create(user=no_email_user)
        WishlistItem.objects.create(
            wishlist=wl,
            name="Item",
            price=Decimal("1000"),
            target_price=Decimal("2000"),
            status="WANT",
        )
        with patch("django.core.mail.send_mail") as mock_mail:
            result = check_wishlist_prices_task()
        mock_mail.assert_not_called()
        assert result["notified"] == 0

    def test_returns_correct_counts(self, user, wishlist, db):
        from network.tasks import check_wishlist_prices_task

        other_user = User.objects.create_user(username="count_user2", email="cu2@test.com", password="pass")
        other_wl = Wishlist.objects.create(user=other_user)
        WishlistItem.objects.create(
            wishlist=wishlist, name="Eligible 1", price=Decimal("1000"),
            target_price=Decimal("2000"), status="WANT",
        )
        WishlistItem.objects.create(
            wishlist=other_wl, name="Eligible 2", price=Decimal("500"),
            target_price=Decimal("1000"), status="WANT",
        )
        WishlistItem.objects.create(
            wishlist=wishlist, name="Not eligible", price=Decimal("9000"),
            target_price=Decimal("5000"), status="WANT",
        )
        with patch("django.core.mail.send_mail", return_value=1):
            result = check_wishlist_prices_task()
        assert result["checked"] == 3
        assert result["notified"] == 2

    def test_does_not_mark_notified_when_send_mail_returns_zero(self, user, wishlist, db):
        from network.tasks import check_wishlist_prices_task

        item = WishlistItem.objects.create(
            wishlist=wishlist,
            name="Zero send",
            price=Decimal("1000"),
            target_price=Decimal("2000"),
            status="WANT",
        )
        with patch("django.core.mail.send_mail", return_value=0) as mock_mail:
            result = check_wishlist_prices_task()
        mock_mail.assert_called_once()
        assert result["notified"] == 0
        item.refresh_from_db()
        assert item.price_notified_at is None

    def test_does_not_mark_notified_when_send_mail_raises(self, user, wishlist, db):
        from network.tasks import check_wishlist_prices_task

        item = WishlistItem.objects.create(
            wishlist=wishlist,
            name="SMTP error",
            price=Decimal("1000"),
            target_price=Decimal("2000"),
            status="WANT",
        )
        with patch("django.core.mail.send_mail", side_effect=Exception("SMTP down")):
            result = check_wishlist_prices_task()
        assert result["notified"] == 0
        item.refresh_from_db()
        assert item.price_notified_at is None
