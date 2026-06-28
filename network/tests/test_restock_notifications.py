"""
Тесты для уведомлений о появлении товара из вишлиста в наличии (restock).

Покрывает:
- notify_wishlist_users_for_product(): GDPR, opt-out, 24h-кулдаун,
  дедупликацию по пользователю, обновление last_notified_at
- Сигнал notify_wishlist_on_restock (pre_save/post_save на Product):
  переход stock 0→N vs N→M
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
from network.services.wishlist_notifications import notify_wishlist_users_for_product

User = get_user_model()

_SEND_MAIL_PATH = "network.services.wishlist_notifications.send_mail"
_NOTIFY_SVC_PATH = "network.services.wishlist_notifications.notify_wishlist_users_for_product"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_user(username: str, email: str | None = None) -> User:
    return User.objects.create_user(
        username=username,
        email=email or f"{username}@test.com",
        password="pass",
    )


def _give_consent(user: User) -> UserProfile:
    profile = user.profile
    profile.consent_date = timezone.now()
    profile.notify_wishlist_available = True
    profile.save(update_fields=["consent_date", "notify_wishlist_available"])
    return profile


def _make_product(name: str = "Widget", stock: int = 0) -> object:
    from datetime import date

    from network.models import NetworkNode, Product

    node, _ = NetworkNode.objects.get_or_create(
        name="Restock Test Factory",
        defaults={
            "node_type": "FACTORY",
            "email": "restock_factory@test.com",
            "country": "RU",
            "city": "Moscow",
            "street": "Test",
            "house_number": "1",
        },
    )
    return Product.objects.create(
        name=name,
        model=f"MDL-{name[:6].upper()}",
        release_date=date(2024, 1, 1),
        price=Decimal("999.00"),
        stock=stock,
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
# Service unit tests: notify_wishlist_users_for_product()
# ---------------------------------------------------------------------------


class TestNotifyWishlistUsersForProduct(TestCase):
    def setUp(self) -> None:
        self.product = _make_product(stock=5)
        self.user = _make_user("rs_user")
        _give_consent(self.user)
        self.item = _make_wishlist_item(self.user, self.product)

    # -- Happy path ----------------------------------------------------------

    def test_sends_email_to_eligible_user(self) -> None:
        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        mock_mail.assert_called_once()
        recipient = mock_mail.call_args.kwargs["recipient_list"][0]
        assert recipient == self.user.email

    def test_email_subject_contains_product_name(self) -> None:
        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        subject: str = mock_mail.call_args.kwargs["subject"]
        assert self.product.name in subject

    def test_email_body_contains_product_name_and_link(self) -> None:
        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        message: str = mock_mail.call_args.kwargs["message"]
        assert self.product.name in message
        assert str(self.product.pk) in message

    # -- Exclusion: GDPR consent ---------------------------------------------

    def test_skips_user_without_gdpr_consent(self) -> None:
        no_consent_user = _make_user("rs_noconsent")
        profile = no_consent_user.profile
        profile.notify_wishlist_available = True
        profile.consent_date = None
        profile.save(update_fields=["notify_wishlist_available", "consent_date"])
        _make_wishlist_item(no_consent_user, self.product)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        emails_sent = [c.kwargs["recipient_list"][0] for c in mock_mail.call_args_list]
        assert no_consent_user.email not in emails_sent

    # -- Exclusion: opt-out --------------------------------------------------

    def test_skips_user_who_opted_out(self) -> None:
        opt_out_user = _make_user("rs_optout")
        profile = opt_out_user.profile
        profile.notify_wishlist_available = False
        profile.consent_date = timezone.now()
        profile.save(update_fields=["notify_wishlist_available", "consent_date"])
        _make_wishlist_item(opt_out_user, self.product)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        emails_sent = [c.kwargs["recipient_list"][0] for c in mock_mail.call_args_list]
        assert opt_out_user.email not in emails_sent

    # -- Cooldown: 24h window ------------------------------------------------

    def test_skips_user_within_24h_cooldown(self) -> None:
        self.item.last_notified_at = timezone.now() - timedelta(hours=12)
        self.item.save(update_fields=["last_notified_at"])

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        mock_mail.assert_not_called()

    def test_sends_when_cooldown_expired(self) -> None:
        self.item.last_notified_at = timezone.now() - timedelta(hours=25)
        self.item.save(update_fields=["last_notified_at"])

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        mock_mail.assert_called_once()

    def test_sends_when_last_notified_at_is_null(self) -> None:
        self.item.last_notified_at = None
        self.item.save(update_fields=["last_notified_at"])

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        mock_mail.assert_called_once()

    # -- Persistence: last_notified_at update --------------------------------

    def test_updates_last_notified_at_after_successful_send(self) -> None:
        assert self.item.last_notified_at is None

        with patch(_SEND_MAIL_PATH):
            notify_wishlist_users_for_product(self.product)

        self.item.refresh_from_db()
        assert self.item.last_notified_at is not None

    def test_does_not_update_last_notified_at_when_send_fails(self) -> None:
        with patch(_SEND_MAIL_PATH, side_effect=Exception("SMTP error")):
            notify_wishlist_users_for_product(self.product)

        self.item.refresh_from_db()
        assert self.item.last_notified_at is None

    # -- Deduplication -------------------------------------------------------

    def test_deduplication_one_email_per_user_with_multiple_items(self) -> None:
        _make_wishlist_item(self.user, self.product)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        assert mock_mail.call_count == 1

    def test_sends_separate_emails_to_multiple_eligible_users(self) -> None:
        user2 = _make_user("rs_user2")
        _give_consent(user2)
        _make_wishlist_item(user2, self.product)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        assert mock_mail.call_count == 2
        emails = {c.kwargs["recipient_list"][0] for c in mock_mail.call_args_list}
        assert self.user.email in emails
        assert user2.email in emails

    # -- Edge cases ----------------------------------------------------------

    def test_skips_non_want_status_items(self) -> None:
        bought_item = _make_wishlist_item(self.user, self.product, status="BOUGHT")

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        bought_item.refresh_from_db()
        assert bought_item.last_notified_at is None
        assert mock_mail.call_count <= 1

    def test_skips_user_without_email_address(self) -> None:
        no_email_user = User.objects.create_user(username="rs_noemail", email="", password="pass")
        profile = no_email_user.profile
        profile.consent_date = timezone.now()
        profile.notify_wishlist_available = True
        profile.save(update_fields=["consent_date", "notify_wishlist_available"])
        _make_wishlist_item(no_email_user, self.product)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(self.product)

        emails = [c.kwargs["recipient_list"][0] for c in mock_mail.call_args_list]
        assert "" not in emails

    def test_no_notifications_when_no_eligible_users(self) -> None:
        product2 = _make_product(name="Orphan", stock=5)

        with patch(_SEND_MAIL_PATH) as mock_mail:
            notify_wishlist_users_for_product(product2)

        mock_mail.assert_not_called()


# ---------------------------------------------------------------------------
# Signal tests: pre_save/post_save on Product (stock transition)
# ---------------------------------------------------------------------------


class TestRestockSignal(TestCase):
    def setUp(self) -> None:
        self.product = _make_product(stock=0)
        self.user = _make_user("sig_rs_user")
        _give_consent(self.user)
        self.item = _make_wishlist_item(self.user, self.product)

    def test_signal_fires_on_zero_to_positive_stock(self) -> None:
        with patch(_NOTIFY_SVC_PATH) as mock_fn, self.captureOnCommitCallbacks(execute=True):
            self.product.stock = 10
            self.product.save(update_fields=["stock"])

        mock_fn.assert_called_once()
        assert mock_fn.call_args.args[0].pk == self.product.pk

    def test_signal_does_not_fire_when_stock_remains_positive(self) -> None:
        self.product.stock = 5
        self.product.save(update_fields=["stock"])

        with patch(_NOTIFY_SVC_PATH) as mock_fn, self.captureOnCommitCallbacks(execute=True):
            self.product.stock = 20
            self.product.save(update_fields=["stock"])

        mock_fn.assert_not_called()

    def test_signal_does_not_fire_when_stock_stays_at_zero(self) -> None:
        with patch(_NOTIFY_SVC_PATH) as mock_fn, self.captureOnCommitCallbacks(execute=True):
            self.product.stock = 0
            self.product.save(update_fields=["stock"])

        mock_fn.assert_not_called()

    def test_signal_does_not_fire_on_new_product_creation(self) -> None:
        from datetime import date

        from network.models import NetworkNode, Product

        node = NetworkNode.objects.first()
        with patch(_NOTIFY_SVC_PATH) as mock_fn, self.captureOnCommitCallbacks(execute=True):
            Product.objects.create(
                name="Brand New",
                model="NEW-001",
                release_date=date(2024, 1, 1),
                price=Decimal("500.00"),
                stock=5,
                network_node=node,
            )

        mock_fn.assert_not_called()

    def test_full_integration_email_sent_on_restock(self) -> None:
        with patch(_SEND_MAIL_PATH) as mock_mail, self.captureOnCommitCallbacks(execute=True):
            self.product.stock = 10
            self.product.save(update_fields=["stock"])

        mock_mail.assert_called_once()
        self.item.refresh_from_db()
        assert self.item.last_notified_at is not None

    def test_signal_does_not_fire_on_non_stock_field_update(self) -> None:
        with patch(_NOTIFY_SVC_PATH) as mock_fn, self.captureOnCommitCallbacks(execute=True):
            self.product.name = "Updated Name"
            self.product.save(update_fields=["name"])

        mock_fn.assert_not_called()


# ---------------------------------------------------------------------------
# API tests: PATCH /api/v1/me/ for notify_wishlist_available toggle
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestRestockNotifyToggle:
    def _auth_client(self, user: User):
        from rest_framework.test import APIClient

        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_notify_wishlist_available_default_true(self) -> None:
        from django.urls import reverse

        user = _make_user("toggle_rs_default")
        client = self._auth_client(user)
        resp = client.get(reverse("me"))
        assert resp.status_code == 200
        assert resp.data["notify_wishlist_available"] is True

    def test_patch_disables_restock_notifications(self) -> None:
        from django.urls import reverse

        user = _make_user("toggle_rs_disable")
        client = self._auth_client(user)
        resp = client.patch(
            reverse("me"),
            {"notify_wishlist_available": False},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.data["notify_wishlist_available"] is False

        profile = UserProfile.objects.get(user=user)
        assert profile.notify_wishlist_available is False

    def test_patch_enables_restock_notifications(self) -> None:
        from django.urls import reverse

        user = _make_user("toggle_rs_enable")
        profile = user.profile
        profile.notify_wishlist_available = False
        profile.save(update_fields=["notify_wishlist_available"])

        client = self._auth_client(user)
        resp = client.patch(
            reverse("me"),
            {"notify_wishlist_available": True},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.data["notify_wishlist_available"] is True

    def test_anonymous_cannot_toggle(self) -> None:
        from django.urls import reverse
        from rest_framework.test import APIClient

        client = APIClient()
        resp = client.patch(
            reverse("me"),
            {"notify_wishlist_available": False},
            format="json",
        )
        assert resp.status_code == 401
