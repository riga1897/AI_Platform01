"""
Тесты GET /api/v1/analytics/demand-signals/ — обезличенные сигналы спроса.

Покрывают:
- permissions (401 / 403 / 200);
- k-anonymity (4 пользователя — скрыто, 5 — видно), хард-флор min_count;
- учёт consent_aggregate_demand=False;
- учёт status (только WANT);
- игнор product=NULL и подсчёт unmatched_items_count;
- отсутствие user_id и заметок в ответе;
- уникальные cities;
- пустую БД;
- фильтр window_days.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import (
    NetworkNode,
    Product,
    UserProfile,
    Wishlist,
    WishlistItem,
)
from network.tests.factories import (
    FactoryNodeFactory,
    ProductFactory,
    RetailNetworkFactory,
    UserFactory,
)


URL_NAME = "analytics-demand-signals"


def _make_user(idx: int, *, account_type: str = UserProfile.AccountType.CUSTOMER, city: str | None = None) -> User:
    user = User.objects.create_user(
        username=f"demand_user_{idx}",
        email=f"demand_{idx}@example.com",
        password="pass12345",
        is_staff=False,
    )
    profile = user.profile
    profile.account_type = account_type
    if city:
        node = RetailNetworkFactory(name=f"Узел-{idx}", city=city)
        profile.node = node  # type: ignore[assignment]
    profile.save()
    return user


def _add_wish(
    user: User,
    product: Product | None,
    *,
    name: str = "Item",
    price: str = "0.00",
    priority: str = WishlistItem.Priority.MEDIUM,
    item_status: str = WishlistItem.Status.WANT,
    consent: bool = True,
    age_days: int = 0,
) -> WishlistItem:
    wishlist, _ = Wishlist.objects.get_or_create(user=user)
    if wishlist.consent_aggregate_demand != consent:
        wishlist.consent_aggregate_demand = consent
        wishlist.save()
    item = WishlistItem.objects.create(
        wishlist=wishlist,
        product=product,
        name=name,
        price=Decimal(price),
        priority=priority,
        status=item_status,
    )
    if age_days:
        WishlistItem.objects.filter(pk=item.pk).update(
            created_at=timezone.now() - timedelta(days=age_days)
        )
        item.refresh_from_db()
    return item


class TestDemandSignalsPermissions(APITestCase):
    def setUp(self) -> None:
        self.url = reverse(URL_NAME)

    def test_unauthenticated_returns_401(self) -> None:
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_returns_403(self) -> None:
        customer = _make_user(1, account_type=UserProfile.AccountType.CUSTOMER)
        self.client.force_authenticate(user=customer)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_b2b_returns_403(self) -> None:
        b2b = _make_user(2, account_type=UserProfile.AccountType.B2B)
        self.client.force_authenticate(user=b2b)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_returns_200(self) -> None:
        employee = UserFactory()  # is_staff=True
        self.client.force_authenticate(user=employee)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_200_OK)


class TestDemandSignalsAggregation(APITestCase):
    def setUp(self) -> None:
        self.url = reverse(URL_NAME)
        self.employee = UserFactory()
        self.client.force_authenticate(user=self.employee)
        node = FactoryNodeFactory(name="Завод-D")
        self.product = ProductFactory(name="iPhone 16", network_node=node)
        self.other_product = ProductFactory(name="MacBook Air", network_node=node)

    def test_empty_db_returns_empty(self) -> None:
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["results"], [])
        self.assertEqual(resp.data["total"], 0)
        self.assertEqual(resp.data["unmatched_items_count"], 0)
        self.assertEqual(resp.data["min_count"], 5)

    def test_k_anonymity_below_floor_hidden(self) -> None:
        for i in range(4):
            _add_wish(_make_user(100 + i), self.product)
        resp = self.client.get(self.url)
        self.assertEqual(resp.data["results"], [])

    def test_k_anonymity_at_floor_visible(self) -> None:
        for i in range(5):
            _add_wish(_make_user(200 + i), self.product, price="100000.00")
        resp = self.client.get(self.url)
        self.assertEqual(len(resp.data["results"]), 1)
        row = resp.data["results"][0]
        self.assertEqual(row["product_id"], self.product.pk)
        self.assertEqual(row["matched_users"], 5)
        self.assertEqual(row["product_name"], "iPhone 16")

    def test_min_count_query_param_clamped_to_floor(self) -> None:
        """Попытка уронить min_count до 1 — всё равно применяется хард-флор 5."""
        for i in range(3):
            _add_wish(_make_user(300 + i), self.product)
        resp = self.client.get(self.url, {"min_count": 1})
        self.assertEqual(resp.data["results"], [])
        self.assertEqual(resp.data["min_count"], 5)

    def test_consent_false_excluded(self) -> None:
        for i in range(5):
            _add_wish(_make_user(400 + i), self.product, consent=False)
        resp = self.client.get(self.url)
        self.assertEqual(resp.data["results"], [])

    def test_status_non_want_excluded(self) -> None:
        for i in range(5):
            _add_wish(
                _make_user(500 + i),
                self.product,
                item_status=WishlistItem.Status.BOUGHT,
            )
        resp = self.client.get(self.url)
        self.assertEqual(resp.data["results"], [])

    def test_null_product_ignored_and_counted_as_unmatched(self) -> None:
        for i in range(5):
            _add_wish(_make_user(600 + i), None, name="Свободный текст")
        resp = self.client.get(self.url)
        self.assertEqual(resp.data["results"], [])
        self.assertEqual(resp.data["unmatched_items_count"], 5)

    def test_high_priority_share_and_avg_price(self) -> None:
        # 3 HIGH + 2 MEDIUM, цены 100/200/300/400/500
        prices = ["100.00", "200.00", "300.00", "400.00", "500.00"]
        priorities = [
            WishlistItem.Priority.HIGH,
            WishlistItem.Priority.HIGH,
            WishlistItem.Priority.HIGH,
            WishlistItem.Priority.MEDIUM,
            WishlistItem.Priority.MEDIUM,
        ]
        for i in range(5):
            _add_wish(
                _make_user(700 + i),
                self.product,
                price=prices[i],
                priority=priorities[i],
            )
        resp = self.client.get(self.url)
        row = resp.data["results"][0]
        self.assertAlmostEqual(row["high_priority_share"], 0.6, places=4)
        self.assertAlmostEqual(row["avg_target_price"], 300.0, places=2)

    def test_response_has_no_user_ids_or_notes(self) -> None:
        for i in range(5):
            _add_wish(_make_user(800 + i), self.product)
        resp = self.client.get(self.url)
        text = str(resp.data)
        self.assertNotIn("user_id", text)
        self.assertNotIn("notes", text)
        # Гарантированно нет приватных идентификаторов в ключах строки.
        for row in resp.data["results"]:
            for forbidden in ("user_id", "user", "notes", "wishlist_id", "wishlist"):
                self.assertNotIn(forbidden, row)

    def test_cities_unique_and_no_user_ids(self) -> None:
        cities = ["Москва", "Москва", "Санкт-Петербург", "Казань", "Казань"]
        for i, city in enumerate(cities):
            user = _make_user(900 + i, city=city)
            _add_wish(user, self.product)
        resp = self.client.get(self.url)
        row = resp.data["results"][0]
        self.assertEqual(sorted(row["cities"]), ["Казань", "Москва", "Санкт-Петербург"])

    def test_window_days_filters_old_items(self) -> None:
        # 5 свежих → видно
        for i in range(5):
            _add_wish(_make_user(1000 + i), self.product, age_days=2)
        resp = self.client.get(self.url, {"window_days": 7})
        self.assertEqual(len(resp.data["results"]), 1)
        self.assertEqual(resp.data["window_days"], 7)

        # А все 5 «старше окна» → скрыто
        WishlistItem.objects.filter(product=self.product).delete()
        for i in range(5):
            _add_wish(_make_user(1100 + i), self.product, age_days=60)
        resp = self.client.get(self.url, {"window_days": 7})
        self.assertEqual(resp.data["results"], [])

    def test_sorted_by_matched_users_desc(self) -> None:
        # product: 6 пользователей; other_product: 5 → product должен идти первым.
        for i in range(6):
            _add_wish(_make_user(1200 + i), self.product)
        for i in range(5):
            _add_wish(_make_user(1300 + i), self.other_product)
        resp = self.client.get(self.url)
        names = [r["product_name"] for r in resp.data["results"]]
        self.assertEqual(names, ["iPhone 16", "MacBook Air"])

    def test_window_days_invalid_falls_back_to_default(self) -> None:
        for i in range(5):
            _add_wish(_make_user(1400 + i), self.product)
        resp = self.client.get(self.url, {"window_days": "abc"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["window_days"], 30)


class TestWishlistItemProductFK(APITestCase):
    """FK product опционален и проставляется при добавлении из каталога."""

    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="fk_user", email="fk@example.com", password="pass12345"
        )
        self.client.force_authenticate(user=self.user)
        node = FactoryNodeFactory(name="ЗаводFK")
        self.product = ProductFactory(name="ProductFK", network_node=node)

    def test_create_without_product_keeps_null(self) -> None:
        url = reverse("wishlistitem-list")
        resp = self.client.post(url, {"name": "Свободный ввод"}, format="json")
        self.assertEqual(resp.status_code, 201)
        item = WishlistItem.objects.get(pk=resp.data["id"])
        self.assertIsNone(item.product)

    def test_create_with_product_id_links_fk(self) -> None:
        url = reverse("wishlistitem-list")
        resp = self.client.post(
            url,
            {"name": self.product.name, "product": self.product.pk},
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        item = WishlistItem.objects.get(pk=resp.data["id"])
        self.assertEqual(item.product_id, self.product.pk)

    def test_product_set_null_on_product_delete(self) -> None:
        wishlist, _ = Wishlist.objects.get_or_create(user=self.user)
        item = WishlistItem.objects.create(
            wishlist=wishlist, product=self.product, name="x"
        )
        self.product.delete()
        item.refresh_from_db()
        self.assertIsNone(item.product)

    def test_default_consent_is_false(self) -> None:
        wishlist, _ = Wishlist.objects.get_or_create(user=self.user)
        self.assertFalse(wishlist.consent_aggregate_demand)


class TestProductIdAlias(APITestCase):
    """Сериализатор принимает product_id как алиас для product (AI Shop совместимость)."""

    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="alias_user", email="alias@example.com", password="pass12345"
        )
        self.client.force_authenticate(user=self.user)
        node = FactoryNodeFactory(name="ЗаводAlias")
        self.product = ProductFactory(name="ProductAlias", network_node=node)
        self.url = reverse("wishlistitem-list")

    def test_create_with_product_id_alias_links_fk(self) -> None:
        resp = self.client.post(
            self.url,
            {"name": self.product.name, "product_id": self.product.pk},
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        item = WishlistItem.objects.get(pk=resp.data["id"])
        self.assertEqual(item.product_id, self.product.pk)


class TestWishlistConsentToggle(APITestCase):
    """PATCH /api/v1/wishlist/ позволяет менять consent_aggregate_demand и
    немедленно исключает позиции из агрегатов спроса."""

    def setUp(self) -> None:
        self.url = reverse("wishlist")
        self.signals_url = reverse(URL_NAME)
        self.user = User.objects.create_user(
            username="consent_user", email="consent@example.com", password="pass12345"
        )

    def test_patch_requires_authentication(self) -> None:
        self.assertEqual(
            self.client.patch(self.url, {"consent_aggregate_demand": False}, format="json").status_code,
            401,
        )

    def test_patch_toggles_consent(self) -> None:
        self.client.force_authenticate(user=self.user)
        resp = self.client.patch(
            self.url, {"consent_aggregate_demand": False}, format="json"
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertFalse(resp.data["consent_aggregate_demand"])
        wl = Wishlist.objects.get(user=self.user)
        self.assertFalse(wl.consent_aggregate_demand)

        # Включаем обратно.
        resp = self.client.patch(
            self.url, {"consent_aggregate_demand": True}, format="json"
        )
        self.assertTrue(resp.data["consent_aggregate_demand"])

    def test_opt_out_excludes_user_from_demand_signals(self) -> None:
        node = FactoryNodeFactory(name="ЗаводOpt")
        product = ProductFactory(name="ProductOpt", network_node=node)
        # 5 пользователей с consent=True → видно
        for i in range(5):
            _add_wish(_make_user(2000 + i), product)
        employee = UserFactory()
        self.client.force_authenticate(user=employee)
        resp = self.client.get(self.signals_url)
        self.assertEqual(len(resp.data["results"]), 1)
        self.assertEqual(resp.data["results"][0]["matched_users"], 5)

        # Один пользователь делает opt-out → 4 пользователя → ниже k-floor → скрыто
        opted_out_user = User.objects.get(username="demand_user_2000")
        self.client.force_authenticate(user=opted_out_user)
        patch_resp = self.client.patch(
            self.url, {"consent_aggregate_demand": False}, format="json"
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.client.force_authenticate(user=employee)
        resp = self.client.get(self.signals_url)
        self.assertEqual(resp.data["results"], [])


class TestEnvDefaultClamp(APITestCase):
    """Если конфиг по env задаёт значение вне границ, view всё равно кламп-ит."""

    def setUp(self) -> None:
        self.url = reverse(URL_NAME)
        self.employee = UserFactory()
        self.client.force_authenticate(user=self.employee)

    def test_window_days_default_above_max_clamped_to_365(self) -> None:
        from electronics_network.config import app_settings
        from unittest.mock import patch

        with patch.object(app_settings, "demand_signal_window_days", 999):
            resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["window_days"], 365)

    def test_min_count_default_below_floor_clamped(self) -> None:
        from electronics_network.config import app_settings
        from unittest.mock import patch

        with patch.object(app_settings, "demand_signal_min_count", 1):
            resp = self.client.get(self.url)
        self.assertEqual(resp.data["min_count"], 5)
