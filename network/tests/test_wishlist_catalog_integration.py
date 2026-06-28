"""
Интеграционный тест: добавление товара из каталога в вишлист через API.

Покрывает:
- POST /api/v1/wishlist/items/ с product id → WishlistItem.product_id заполнен;
- при достижении k-anonymity (5 пользователей) позиция появляется в
  GET /api/v1/analytics/demand-signals/.
"""

from __future__ import annotations

from decimal import Decimal

from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import UserProfile, Wishlist, WishlistItem
from network.tests.factories import (
    FactoryNodeFactory,
    ProductFactory,
    UserFactory,
)


class TestAddCatalogProductToWishlist(APITestCase):
    """POST wishlist/items/ с product id сохраняет FK и виден в demand-signals."""

    def setUp(self) -> None:
        self.items_url = reverse("wishlistitem-list")
        self.signals_url = reverse("analytics-demand-signals")

        node = FactoryNodeFactory(name="Завод-Integration")
        self.product = ProductFactory(
            name="Флагманский смартфон",
            network_node=node,
        )
        self.employee = UserFactory()  # is_staff=True → доступ к demand-signals

    def _make_customer(self, idx: int) -> User:
        user = User.objects.create_user(
            username=f"cat_user_{idx}",
            email=f"cat_{idx}@example.com",
            password="pass12345",
        )
        profile = user.profile
        profile.account_type = UserProfile.AccountType.CUSTOMER
        profile.save()
        return user

    def test_post_with_product_id_fills_fk(self) -> None:
        """POST с product id → WishlistItem.product_id заполнен."""
        user = self._make_customer(0)
        self.client.force_authenticate(user=user)

        resp = self.client.post(
            self.items_url,
            {
                "name": self.product.name,
                "product": self.product.pk,
                "price": "49990.00",
            },
            format="json",
        )

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.content)
        item = WishlistItem.objects.get(pk=resp.data["id"])
        self.assertEqual(item.product_id, self.product.pk)

    def test_catalog_product_appears_in_demand_signals_at_k_floor(self) -> None:
        """5 пользователей добавляют товар через API → он виден в demand-signals."""
        for i in range(5):
            user = self._make_customer(10 + i)
            # Убедимся, что вишлист согласован на агрегацию (по умолчанию True)
            wishlist, _ = Wishlist.objects.get_or_create(user=user)
            wishlist.consent_aggregate_demand = True
            wishlist.save()

            self.client.force_authenticate(user=user)
            resp = self.client.post(
                self.items_url,
                {
                    "name": self.product.name,
                    "product": self.product.pk,
                    "price": "49990.00",
                },
                format="json",
            )
            self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.content)

        # Проверяем, что demand-signals возвращает продукт
        self.client.force_authenticate(user=self.employee)
        resp = self.client.get(self.signals_url)

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data["results"]), 1)
        result = resp.data["results"][0]
        self.assertEqual(result["product_id"], self.product.pk)
        self.assertEqual(result["product_name"], "Флагманский смартфон")
        self.assertEqual(result["matched_users"], 5)

    def test_below_k_floor_not_visible_in_demand_signals(self) -> None:
        """4 пользователя < k-floor → продукт не виден в demand-signals."""
        for i in range(4):
            user = self._make_customer(20 + i)
            wishlist, _ = Wishlist.objects.get_or_create(user=user)
            wishlist.consent_aggregate_demand = True
            wishlist.save()

            self.client.force_authenticate(user=user)
            self.client.post(
                self.items_url,
                {
                    "name": self.product.name,
                    "product": self.product.pk,
                    "price": "49990.00",
                },
                format="json",
            )

        self.client.force_authenticate(user=self.employee)
        resp = self.client.get(self.signals_url)

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["results"], [])

    def test_post_without_product_sets_null_and_counted_as_unmatched(self) -> None:
        """POST без product id → WishlistItem.product_id = NULL → unmatched_items_count."""
        user = self._make_customer(30)
        wishlist, _ = Wishlist.objects.get_or_create(user=user)
        wishlist.consent_aggregate_demand = True
        wishlist.save()

        self.client.force_authenticate(user=user)
        resp = self.client.post(
            self.items_url,
            {"name": "Произвольный товар", "price": "1000.00"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        item = WishlistItem.objects.get(pk=resp.data["id"])
        self.assertIsNone(item.product_id)

        # Проверяем что unmatched_items_count > 0
        self.client.force_authenticate(user=self.employee)
        resp = self.client.get(self.signals_url)
        self.assertGreater(resp.data["unmatched_items_count"], 0)
