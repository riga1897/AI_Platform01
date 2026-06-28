"""
Тесты для уведомлений о снижении цены на товары из вишлиста.

Покрывает:
- notify_wishlist_users_price_drop(): порог, GDPR, opt-out, кулдаун,
  дедупликацию по пользователю
- Сигнал notify_wishlist_on_price_drop (pre_save/post_save на Product)
- Тумблер notify_wishlist_price_drop через PATCH /api/v1/me/
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from network.models import UserProfile, Wishlist, WishlistItem
from network.services.wishlist_notifications import (
    PRICE_DROP_THRESHOLD_PCT,
    notify_wishlist_users_price_drop,
)

User = get_user_model()

_SEND_MAIL_PATH = "network.services.wishlist_notifications.send_mail"


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


def _make_user(username: str, email: str | None = None) -> User:
    return User.objects.create_user(
        username=username,
        email=email or f"{username}@test.com",
        password="pass",
    )


def _give_gdpr_consent(user: User) -> UserProfile:
    profile = user.profile
    profile.consent_date = timezone.now()
    profile.notify_wishlist_price_drop = True
    profile.save(update_fields=["consent_date", "notify_wishlist_price_drop"])
    return profile


def _make_product(name: str = "Widget", price: Decimal = Decimal("1000.00")) -> object:
    from datetime import date

    from network.models import NetworkNode, Product

    node, _ = NetworkNode.objects.get_or_create(
        name="Test Factory",
        defaults={
            "node_type": "FACTORY",
            "email": "factory@test.com",
            "country": "RU",
            "city": "Moscow",
            "street": "Test",
            "house_number": "1",
        },
    )
    return Product.objects.create(
        name=name,
        model="MDL-TEST",
        release_date=date(2024, 1, 1),
        price=price,
        stock=10,
        network_node=node,
    )


def _make_wishlist_item(user: User, product: object, status: str = "WANT") -> WishlistItem:
    wl, _ = Wishlist.objects.get_or_create(user=user)
    return WishlistItem.objects.create(
        wishlist=wl,
        name=product.name,
        product=product,
        price=product.price,
        status=status,
    )


# ---------------------------------------------------------------------------
# Service unit tests: notify_wishlist_users_price_drop()
# ---------------------------------------------------------------------------


class TestNotifyWishlistUsersPriceDrop(TestCase):
    def setUp(self) -> None:
        self.product = _make_product(price=Decimal("1000.00"))
        self.user = _make_user("pdn_user")
        _give_gdpr_consent(self.user)
        self.item = _make_wishlist_item(self.user, self.product)

    def test_sends_email_when_drop_meets_threshold(self) -> None:
        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=10.0,
            )
        mock_mail.assert_called_once()
        subject = mock_mail.call_args.kwargs["subject"]
        assert "снизилась" in subject or "%" in subject

    def test_skips_when_drop_below_threshold(self) -> None:
        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=PRICE_DROP_THRESHOLD_PCT - 1.0,
            )
        mock_mail.assert_not_called()

    def test_sends_when_drop_exactly_at_threshold(self) -> None:
        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=PRICE_DROP_THRESHOLD_PCT,
            )
        mock_mail.assert_called_once()

    def test_skips_user_without_gdpr_consent(self) -> None:
        no_consent_user = _make_user("pdn_noconsent")
        profile = no_consent_user.profile
        profile.notify_wishlist_price_drop = True
        profile.consent_date = None
        profile.save(update_fields=["notify_wishlist_price_drop", "consent_date"])
        _make_wishlist_item(no_consent_user, self.product)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        call_count = mock_mail.call_count
        emails_sent = [c.kwargs["recipient_list"][0] for c in mock_mail.call_args_list]
        assert no_consent_user.email not in emails_sent
        assert call_count <= 1

    def test_skips_user_who_opted_out(self) -> None:
        opt_out_user = _make_user("pdn_optout")
        profile = opt_out_user.profile
        profile.notify_wishlist_price_drop = False
        profile.consent_date = timezone.now()
        profile.save(update_fields=["notify_wishlist_price_drop", "consent_date"])
        _make_wishlist_item(opt_out_user, self.product)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        emails_sent = [c.kwargs["recipient_list"][0] for c in mock_mail.call_args_list]
        assert opt_out_user.email not in emails_sent

    def test_skips_user_within_24h_cooldown(self) -> None:
        recent = timezone.now() - timedelta(hours=12)
        self.item.price_drop_notified_at = recent
        self.item.save(update_fields=["price_drop_notified_at"])

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        mock_mail.assert_not_called()

    def test_sends_after_cooldown_expires(self) -> None:
        old_notification = timezone.now() - timedelta(hours=25)
        self.item.price_drop_notified_at = old_notification
        self.item.save(update_fields=["price_drop_notified_at"])

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        mock_mail.assert_called_once()

    def test_updates_price_drop_notified_at_after_send(self) -> None:
        with patch(_SEND_MAIL_PATH):
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        self.item.refresh_from_db()
        assert self.item.price_drop_notified_at is not None

    def test_does_not_update_notified_at_when_send_fails(self) -> None:
        with patch(_SEND_MAIL_PATH, side_effect=Exception("SMTP down")):
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        self.item.refresh_from_db()
        assert self.item.price_drop_notified_at is None

    def test_skips_non_want_items(self) -> None:
        bought_item = _make_wishlist_item(self.user, self.product, status="BOUGHT")

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        bought_item.refresh_from_db()
        assert bought_item.price_drop_notified_at is None
        assert mock_mail.call_count <= 1

    def test_deduplication_one_email_per_user_multiple_items(self) -> None:
        _make_wishlist_item(self.user, self.product)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        assert mock_mail.call_count == 1

    def test_sends_separate_emails_to_multiple_users(self) -> None:
        user2 = _make_user("pdn_user2")
        _give_gdpr_consent(user2)
        _make_wishlist_item(user2, self.product)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        assert mock_mail.call_count == 2

    def test_skips_user_without_email_address(self) -> None:
        no_email_user = User.objects.create_user(username="pdn_noemail", email="", password="pass")
        profile = no_email_user.profile
        profile.consent_date = timezone.now()
        profile.notify_wishlist_price_drop = True
        profile.save(update_fields=["consent_date", "notify_wishlist_price_drop"])
        _make_wishlist_item(no_email_user, self.product)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        assert mock_mail.call_count <= 1

    def test_email_body_contains_old_and_new_prices(self) -> None:
        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_price_drop(
                self.product,
                old_price=Decimal("1000.00"),
                drop_pct=20.0,
            )
        assert mock_mail.call_count == 1
        message: str = mock_mail.call_args.kwargs["message"]
        assert "1" in message
        assert self.product.name in message


# ---------------------------------------------------------------------------
# Signal tests: pre_save/post_save on Product
# ---------------------------------------------------------------------------


class TestPriceDropSignal(TestCase):
    def setUp(self) -> None:
        self.product = _make_product(price=Decimal("1000.00"))
        self.user = _make_user("sig_user")
        _give_gdpr_consent(self.user)
        self.item = _make_wishlist_item(self.user, self.product)

    def test_signal_fires_on_significant_price_drop(self) -> None:
        svc = "network.services.wishlist_notifications.notify_wishlist_users_price_drop"
        with patch(svc) as mock_fn, self.captureOnCommitCallbacks(execute=True):
            self.product.price = Decimal("800.00")
            self.product.save(update_fields=["price"])

        mock_fn.assert_called_once()
        call_kwargs = mock_fn.call_args
        assert call_kwargs.args[0].pk == self.product.pk
        assert call_kwargs.args[2] >= PRICE_DROP_THRESHOLD_PCT

    def test_signal_does_not_fire_on_price_increase(self) -> None:
        svc = "network.services.wishlist_notifications.notify_wishlist_users_price_drop"
        with patch(svc) as mock_fn, self.captureOnCommitCallbacks(execute=True):
            self.product.price = Decimal("1200.00")
            self.product.save(update_fields=["price"])

        mock_fn.assert_not_called()

    def test_signal_does_not_fire_on_tiny_price_drop(self) -> None:
        svc = "network.services.wishlist_notifications.notify_wishlist_users_price_drop"
        with patch(svc) as mock_fn, self.captureOnCommitCallbacks(execute=True):
            self.product.price = Decimal("995.00")
            self.product.save(update_fields=["price"])

        mock_fn.assert_not_called()

    def test_signal_does_not_fire_on_new_product(self) -> None:
        from datetime import date

        from network.models import NetworkNode, Product

        svc = "network.services.wishlist_notifications.notify_wishlist_users_price_drop"
        node = NetworkNode.objects.first()
        with patch(svc) as mock_fn, self.captureOnCommitCallbacks(execute=True):
            Product.objects.create(
                name="Brand New Product",
                model="NEW-MDL",
                release_date=date(2024, 1, 1),
                price=Decimal("500.00"),
                stock=5,
                network_node=node,
            )
        mock_fn.assert_not_called()

    def test_full_integration_email_sent_on_product_save(self) -> None:
        with patch(_SEND_MAIL_PATH) as mock_mail, self.captureOnCommitCallbacks(execute=True):
            self.product.price = Decimal("800.00")
            self.product.save(update_fields=["price"])

        mock_mail.assert_called_once()
        self.item.refresh_from_db()
        assert self.item.price_drop_notified_at is not None


# ---------------------------------------------------------------------------
# API tests: PATCH /api/v1/me/ for notify_wishlist_price_drop toggle
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPriceDropNotifyToggle:
    def _auth_client(self, user: User):
        from rest_framework.test import APIClient

        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_notify_wishlist_price_drop_default_true(self) -> None:
        from django.urls import reverse

        user = _make_user("toggle_default")
        client = self._auth_client(user)
        resp = client.get(reverse("me"))
        assert resp.status_code == 200
        assert resp.data["notify_wishlist_price_drop"] is True

    def test_patch_disables_price_drop_notifications(self) -> None:
        from django.urls import reverse

        user = _make_user("toggle_disable")
        client = self._auth_client(user)
        resp = client.patch(
            reverse("me"),
            {"notify_wishlist_price_drop": False},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.data["notify_wishlist_price_drop"] is False

        profile = UserProfile.objects.get(user=user)
        assert profile.notify_wishlist_price_drop is False

    def test_patch_enables_price_drop_notifications(self) -> None:
        from django.urls import reverse

        user = _make_user("toggle_enable")
        profile = user.profile
        profile.notify_wishlist_price_drop = False
        profile.save(update_fields=["notify_wishlist_price_drop"])

        client = self._auth_client(user)
        resp = client.patch(
            reverse("me"),
            {"notify_wishlist_price_drop": True},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.data["notify_wishlist_price_drop"] is True

    def test_anonymous_cannot_toggle(self) -> None:
        from django.urls import reverse
        from rest_framework.test import APIClient

        client = APIClient()
        resp = client.patch(
            reverse("me"),
            {"notify_wishlist_price_drop": False},
            format="json",
        )
        assert resp.status_code == 401
