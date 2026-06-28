"""
Тесты публичного AI Shop API (`/api/v1/shop/...`).

Покрывают:
- ShopCategoryListView (список категорий)
- ShopProductListView (фильтр по категории, поиск, in_stock, пагинация, валидация)
- ShopProductDetailView (200 / 404)
- ShopCheckoutView (валидация, транзакция, расчёт total, привязка buyer)
- ShopMyOrdersView (изоляция между пользователями, сортировка, состав заказа)
- ShopPayOrderView (оплата заказа, статус PENDING → CONFIRMED, изоляция, ошибки)
- build_orders_from_cart (несуществующий товар — ValidationError)
- TestStockDeductionOnCheckout (списание, нехватка, StockMovement, конкурентность)
- TestMultiSellerCheckout (разделение корзины по продавцам)
- TestOrderStatusNotification (email при смене статуса заказа)

Цель — 100% покрытие network/views/shop.py и network/serializers/shop.py.
"""

from __future__ import annotations

import threading
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TransactionTestCase
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from network.models import Category, Order, OrderItem, Product, StockMovement
from network.tests.factories import FactoryNodeFactory, ProductFactory, UserFactory

API_V1 = "/api/v1"


def _make_product(*, name: str, brand: str = "Apple", category=None, node=None,
                  price: str = "1000.00", stock: int = 10, currency: str = "RUB") -> Product:
    return ProductFactory(
        name=name,
        brand=brand,
        category=category,
        network_node=node or FactoryNodeFactory(),
        price=Decimal(price),
        currency=currency,
        stock=stock,
        release_date=date(2024, 1, 1),
    )


class TestShopCategoryListView(APITestCase):
    """GET /api/v1/shop/categories/."""

    def setUp(self) -> None:
        self.user = UserFactory()
        self.url = f"{API_V1}/shop/categories/"

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_returns_categories_sorted_by_name(self) -> None:
        Category.objects.create(name="Смартфоны", slug="smartphones")
        Category.objects.create(name="Аудио", slug="audio")
        Category.objects.create(name="Ноутбуки", slug="laptops")
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [c["name"] for c in response.data]
        self.assertEqual(names, ["Аудио", "Ноутбуки", "Смартфоны"])

    def test_returns_empty_list_when_no_categories(self) -> None:
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])


class TestShopProductListView(APITestCase):
    """GET /api/v1/shop/products/."""

    def setUp(self) -> None:
        self.user = UserFactory()
        self.url = f"{API_V1}/shop/products/"
        self.node = FactoryNodeFactory()
        self.cat_phone = Category.objects.create(name="Смартфоны", slug="smartphones")
        self.cat_audio = Category.objects.create(name="Аудио", slug="audio")

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_lists_all_products_paginated(self) -> None:
        for i in range(5):
            _make_product(name=f"Prod {i}", category=self.cat_phone, node=self.node)
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 5)
        self.assertEqual(len(response.data["results"]), 5)

    def test_filter_by_category(self) -> None:
        _make_product(name="iPhone", category=self.cat_phone, node=self.node)
        _make_product(name="AirPods", category=self.cat_audio, node=self.node)
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url, {"category": self.cat_phone.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], "iPhone")

    def test_filter_by_category_invalid_returns_400(self) -> None:
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url, {"category": "abc"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("category", response.data["detail"])

    def test_search_by_name_case_insensitive(self) -> None:
        _make_product(name="iPhone 15 Pro", category=self.cat_phone, node=self.node)
        _make_product(name="Galaxy S24", brand="Samsung", category=self.cat_phone, node=self.node)
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url, {"search": "iphone"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], "iPhone 15 Pro")

    def test_search_by_brand(self) -> None:
        _make_product(name="X", brand="Apple", node=self.node)
        _make_product(name="Y", brand="Samsung", node=self.node)
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url, {"search": "samsung"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["brand"], "Samsung")

    def test_search_blank_is_ignored(self) -> None:
        _make_product(name="A", node=self.node)
        _make_product(name="B", node=self.node)
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url, {"search": "   "})
        self.assertEqual(response.data["count"], 2)

    def test_in_stock_filter(self) -> None:
        _make_product(name="In Stock", node=self.node, stock=5)
        _make_product(name="Sold Out", node=self.node, stock=0)
        self.client.force_authenticate(self.user)
        for flag in ("1", "true", "yes"):
            response = self.client.get(self.url, {"in_stock": flag})
            self.assertEqual(response.data["count"], 1, f"flag={flag}")
            self.assertEqual(response.data["results"][0]["name"], "In Stock")

    def test_in_stock_false_returns_all(self) -> None:
        _make_product(name="A", node=self.node, stock=5)
        _make_product(name="B", node=self.node, stock=0)
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url, {"in_stock": "0"})
        self.assertEqual(response.data["count"], 2)

    def test_pagination_page_size(self) -> None:
        for i in range(30):
            _make_product(name=f"Prod {i:02d}", node=self.node)
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url, {"page_size": 5})
        self.assertEqual(response.data["count"], 30)
        self.assertEqual(len(response.data["results"]), 5)
        self.assertIsNotNone(response.data["next"])


class TestShopProductDetailView(APITestCase):
    """GET /api/v1/shop/products/<id>/."""

    def setUp(self) -> None:
        self.user = UserFactory()
        self.node = FactoryNodeFactory()

    def test_unauthenticated_returns_401(self) -> None:
        product = _make_product(name="X", node=self.node)
        response = self.client.get(f"{API_V1}/shop/products/{product.pk}/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_returns_product_card(self) -> None:
        product = _make_product(name="iPhone", node=self.node, price="99990.00")
        self.client.force_authenticate(self.user)
        response = self.client.get(f"{API_V1}/shop/products/{product.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "iPhone")
        self.assertEqual(response.data["price"], "99990.00")
        self.assertIn("price_display", response.data)

    def test_not_found_returns_404(self) -> None:
        self.client.force_authenticate(self.user)
        response = self.client.get(f"{API_V1}/shop/products/999999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class TestShopCheckoutView(APITestCase):
    """POST /api/v1/shop/checkout/ — checkout returns a list of orders."""

    def setUp(self) -> None:
        self.user = UserFactory()
        self.url = f"{API_V1}/shop/checkout/"
        self.node = FactoryNodeFactory()
        self.p1 = _make_product(name="P1", node=self.node, price="100.00", currency="RUB")
        self.p2 = _make_product(name="P2", node=self.node, price="250.50", currency="RUB")

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.post(self.url, {"items": [{"product_id": self.p1.pk, "quantity": 1}]}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_creates_order_with_items_and_total(self) -> None:
        self.client.force_authenticate(self.user)
        payload = {
            "items": [
                {"product_id": self.p1.pk, "quantity": 2},
                {"product_id": self.p2.pk, "quantity": 1},
            ],
            "note": "Доставить вечером",
        }
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertIsInstance(response.data, list)
        self.assertEqual(len(response.data), 1, "Один продавец → один заказ")
        order_data = response.data[0]
        # 2*100 + 1*250.50 = 450.50
        self.assertEqual(order_data["total_amount"], "450.50")
        self.assertEqual(order_data["status"], Order.Status.PENDING)
        self.assertEqual(order_data["currency"], "RUB")
        self.assertEqual(order_data["seller_node"], self.node.pk)
        self.assertEqual(order_data["buyer"], self.user.pk)
        self.assertEqual(order_data["note"], "Доставить вечером")
        self.assertEqual(len(order_data["items"]), 2)

        order = Order.objects.get(pk=order_data["id"])
        self.assertEqual(order.buyer_id, self.user.pk)
        self.assertEqual(order.items.count(), 2)
        items = list(order.items.order_by("product__name"))
        self.assertEqual(items[0].quantity, 2)
        self.assertEqual(items[0].unit_price, Decimal("100.00"))
        self.assertEqual(items[1].quantity, 1)
        self.assertEqual(items[1].unit_price, Decimal("250.50"))

    def test_empty_items_returns_400(self) -> None:
        self.client.force_authenticate(self.user)
        response = self.client.post(self.url, {"items": []}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("items", response.data)

    def test_quantity_zero_returns_400(self) -> None:
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {"items": [{"product_id": self.p1.pk, "quantity": 0}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_quantity_negative_returns_400(self) -> None:
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {"items": [{"product_id": self.p1.pk, "quantity": -1}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_product_returns_400(self) -> None:
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {"items": [{"product_id": 999999, "quantity": 1}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("items", response.data)

    def test_note_optional_defaults_to_empty(self) -> None:
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {"items": [{"product_id": self.p1.pk, "quantity": 1}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data[0]["note"], "")

    def test_currency_taken_from_first_product(self) -> None:
        node2 = FactoryNodeFactory()
        usd_product = _make_product(name="USD-only", node=node2, price="50.00", currency="USD")
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {"items": [{"product_id": usd_product.pk, "quantity": 3}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data[0]["currency"], "USD")
        self.assertEqual(response.data[0]["total_amount"], "150.00")

    def test_single_seller_returns_one_order_list(self) -> None:
        """Товары одного продавца → список из одного заказа."""
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": self.p1.pk, "quantity": 1},
                    {"product_id": self.p2.pk, "quantity": 1},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsInstance(response.data, list)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["seller_node"], self.node.pk)

    def test_no_partial_create_on_validation_error(self) -> None:
        """Если хоть один товар невалидный — заказы не создаются вообще."""
        self.client.force_authenticate(self.user)
        before = Order.objects.count()
        before_items = OrderItem.objects.count()
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": self.p1.pk, "quantity": 1},
                    {"product_id": 9999999, "quantity": 1},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.objects.count(), before)
        self.assertEqual(OrderItem.objects.count(), before_items)


class TestMultiSellerCheckout(APITestCase):
    """
    Тесты разделения корзины по продавцам.

    Если товары принадлежат разным seller_node, checkout создаёт
    по одному Order на каждого продавца.
    """

    def setUp(self) -> None:
        self.user = UserFactory()
        self.url = f"{API_V1}/shop/checkout/"
        self.node_a = FactoryNodeFactory()
        self.node_b = FactoryNodeFactory()
        self.prod_a1 = _make_product(name="A1", node=self.node_a, price="100.00", currency="RUB", stock=10)
        self.prod_a2 = _make_product(name="A2", node=self.node_a, price="200.00", currency="RUB", stock=10)
        self.prod_b1 = _make_product(name="B1", node=self.node_b, price="50.00", currency="RUB", stock=10)

    def test_two_sellers_creates_two_orders(self) -> None:
        """Товары от двух продавцов → два отдельных заказа."""
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": self.prod_a1.pk, "quantity": 2},
                    {"product_id": self.prod_b1.pk, "quantity": 3},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsInstance(response.data, list)
        self.assertEqual(len(response.data), 2, "Два продавца → два заказа")

        seller_nodes = {o["seller_node"] for o in response.data}
        self.assertIn(self.node_a.pk, seller_nodes)
        self.assertIn(self.node_b.pk, seller_nodes)

        order_a = next(o for o in response.data if o["seller_node"] == self.node_a.pk)
        order_b = next(o for o in response.data if o["seller_node"] == self.node_b.pk)

        self.assertEqual(order_a["total_amount"], "200.00")  # 2 * 100
        self.assertEqual(order_b["total_amount"], "150.00")  # 3 * 50
        self.assertEqual(len(order_a["items"]), 1)
        self.assertEqual(len(order_b["items"]), 1)

    def test_two_sellers_each_order_has_correct_buyer(self) -> None:
        """Оба заказа привязаны к правильному покупателю."""
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": self.prod_a1.pk, "quantity": 1},
                    {"product_id": self.prod_b1.pk, "quantity": 1},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        for order_data in response.data:
            self.assertEqual(order_data["buyer"], self.user.pk)
            self.assertEqual(order_data["status"], Order.Status.PENDING)

    def test_two_sellers_stock_deducted_for_all(self) -> None:
        """Остатки списываются для каждого продавца."""
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": self.prod_a1.pk, "quantity": 3},
                    {"product_id": self.prod_b1.pk, "quantity": 4},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.prod_a1.refresh_from_db()
        self.prod_b1.refresh_from_db()
        self.assertEqual(self.prod_a1.stock, 7)
        self.assertEqual(self.prod_b1.stock, 6)

    def test_two_sellers_stock_movements_created(self) -> None:
        """Для каждой позиции создаётся StockMovement OUT."""
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": self.prod_a1.pk, "quantity": 2},
                    {"product_id": self.prod_b1.pk, "quantity": 1},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        mv_a = StockMovement.objects.filter(
            inventory__product=self.prod_a1,
            movement_type=StockMovement.MovementType.OUT,
        ).first()
        mv_b = StockMovement.objects.filter(
            inventory__product=self.prod_b1,
            movement_type=StockMovement.MovementType.OUT,
        ).first()
        self.assertIsNotNone(mv_a)
        self.assertIsNotNone(mv_b)
        self.assertEqual(mv_a.quantity, -2)  # type: ignore[union-attr]
        self.assertEqual(mv_b.quantity, -1)  # type: ignore[union-attr]

    def test_three_sellers_creates_three_orders(self) -> None:
        """Три продавца → три заказа."""
        node_c = FactoryNodeFactory()
        prod_c = _make_product(name="C1", node=node_c, price="75.00", currency="RUB", stock=5)
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": self.prod_a1.pk, "quantity": 1},
                    {"product_id": self.prod_b1.pk, "quantity": 1},
                    {"product_id": prod_c.pk, "quantity": 1},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(response.data), 3)

    def test_mixed_cart_with_multiple_items_per_seller(self) -> None:
        """Несколько позиций от одного продавца объединяются в один заказ."""
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": self.prod_a1.pk, "quantity": 1},
                    {"product_id": self.prod_a2.pk, "quantity": 2},
                    {"product_id": self.prod_b1.pk, "quantity": 1},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(response.data), 2, "node_a (2 позиции) + node_b (1 позиция) = 2 заказа")

        order_a = next(o for o in response.data if o["seller_node"] == self.node_a.pk)
        self.assertEqual(len(order_a["items"]), 2, "Оба товара node_a в одном заказе")
        # total_a = 1*100 + 2*200 = 500
        self.assertEqual(order_a["total_amount"], "500.00")

    def test_multi_seller_note_shared_across_orders(self) -> None:
        """Примечание передаётся в каждый из созданных заказов."""
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": self.prod_a1.pk, "quantity": 1},
                    {"product_id": self.prod_b1.pk, "quantity": 1},
                ],
                "note": "Срочная доставка",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        for order_data in response.data:
            self.assertEqual(order_data["note"], "Срочная доставка")

    def test_multi_seller_no_orders_on_stock_failure(self) -> None:
        """Если у любого товара не хватает остатка — ни одного заказа не создаётся."""
        scarce = _make_product(name="Scarce", node=self.node_b, price="10.00", currency="RUB", stock=1)
        before = Order.objects.count()
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": self.prod_a1.pk, "quantity": 1},
                    {"product_id": scarce.pk, "quantity": 5},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.objects.count(), before)
        scarce.refresh_from_db()
        self.assertEqual(scarce.stock, 1)


class TestShopMyOrdersView(APITestCase):
    """GET /api/v1/shop/orders/."""

    def setUp(self) -> None:
        self.user = UserFactory()
        self.other = UserFactory(username="other_user")
        self.url = f"{API_V1}/shop/orders/"
        self.node = FactoryNodeFactory()
        self.product = _make_product(name="P", node=self.node, price="100.00")

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_returns_only_my_orders(self) -> None:
        # 2 заказа от self.user, 1 от другого
        for _ in range(2):
            self.client.force_authenticate(self.user)
            self.client.post(
                f"{API_V1}/shop/checkout/",
                {"items": [{"product_id": self.product.pk, "quantity": 1}]},
                format="json",
            )
        self.client.force_authenticate(self.other)
        self.client.post(
            f"{API_V1}/shop/checkout/",
            {"items": [{"product_id": self.product.pk, "quantity": 1}]},
            format="json",
        )

        self.client.force_authenticate(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)
        for order in response.data:
            self.assertEqual(order["buyer"], self.user.pk)

    def test_returns_empty_list_when_no_orders(self) -> None:
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])

    def test_orders_sorted_newest_first(self) -> None:
        self.client.force_authenticate(self.user)
        ids: list[int] = []
        for _ in range(3):
            r = self.client.post(
                f"{API_V1}/shop/checkout/",
                {"items": [{"product_id": self.product.pk, "quantity": 1}]},
                format="json",
            )
            ids.append(r.data[0]["id"])

        response = self.client.get(self.url)
        returned_ids = [o["id"] for o in response.data]
        self.assertEqual(returned_ids, list(reversed(ids)))

    def test_orders_include_items(self) -> None:
        self.client.force_authenticate(self.user)
        self.client.post(
            f"{API_V1}/shop/checkout/",
            {"items": [{"product_id": self.product.pk, "quantity": 4}]},
            format="json",
        )
        response = self.client.get(self.url)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(len(response.data[0]["items"]), 1)
        self.assertEqual(response.data[0]["items"][0]["quantity"], 4)


class TestStockDeductionOnCheckout(APITestCase):
    """Списание остатков при оформлении заказа."""

    def setUp(self) -> None:
        self.user = UserFactory()
        self.url = f"{API_V1}/shop/checkout/"
        self.node = FactoryNodeFactory()

    def test_stock_deducted_after_successful_checkout(self) -> None:
        product = _make_product(name="Widget", node=self.node, price="50.00", stock=10)
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {"items": [{"product_id": product.pk, "quantity": 3}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        product.refresh_from_db()
        self.assertEqual(product.stock, 7)

    def test_stock_deducted_for_multiple_items(self) -> None:
        p1 = _make_product(name="A", node=self.node, price="10.00", stock=20)
        p2 = _make_product(name="B", node=self.node, price="20.00", stock=15)
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": p1.pk, "quantity": 5},
                    {"product_id": p2.pk, "quantity": 4},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        p1.refresh_from_db()
        p2.refresh_from_db()
        self.assertEqual(p1.stock, 15)
        self.assertEqual(p2.stock, 11)

    def test_checkout_fails_when_stock_insufficient(self) -> None:
        product = _make_product(name="Scarce", node=self.node, price="100.00", stock=5)
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {"items": [{"product_id": product.pk, "quantity": 6}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("items", response.data)
        self.assertIn("Scarce", str(response.data["items"]))
        self.assertIn("5", str(response.data["items"]))

    def test_stock_not_changed_when_checkout_fails(self) -> None:
        product = _make_product(name="Scarce", node=self.node, price="100.00", stock=2)
        before_count = Order.objects.count()
        self.client.force_authenticate(self.user)
        self.client.post(
            self.url,
            {"items": [{"product_id": product.pk, "quantity": 10}]},
            format="json",
        )
        product.refresh_from_db()
        self.assertEqual(product.stock, 2)
        self.assertEqual(Order.objects.count(), before_count)

    def test_checkout_fails_at_zero_stock(self) -> None:
        product = _make_product(name="Sold Out", node=self.node, price="50.00", stock=0)
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {"items": [{"product_id": product.pk, "quantity": 1}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_stock_movement_out_created(self) -> None:
        product = _make_product(name="Tracked", node=self.node, price="80.00", stock=10)
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {"items": [{"product_id": product.pk, "quantity": 3}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        movement = StockMovement.objects.filter(
            inventory__product=product,
            movement_type=StockMovement.MovementType.OUT,
        ).first()
        self.assertIsNotNone(movement)
        self.assertEqual(movement.quantity, -3)  # type: ignore[union-attr]

    def test_stock_movement_linked_to_order_item(self) -> None:
        product = _make_product(name="Linked", node=self.node, price="50.00", stock=10)
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {"items": [{"product_id": product.pk, "quantity": 2}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        order_id = response.data[0]["id"]
        order_item = OrderItem.objects.get(order_id=order_id, product=product)
        movement = StockMovement.objects.filter(order_item=order_item).first()
        self.assertIsNotNone(movement)
        self.assertEqual(movement.movement_type, StockMovement.MovementType.OUT)  # type: ignore[union-attr]

    def test_concurrent_checkout_no_double_deduction(self) -> None:
        """Два последовательных checkout корректно списывают остаток без задвоения."""
        product = _make_product(name="Popular", node=self.node, price="30.00", stock=5)
        user2 = UserFactory(username="buyer2")

        self.client.force_authenticate(self.user)
        r1 = self.client.post(
            self.url,
            {"items": [{"product_id": product.pk, "quantity": 3}]},
            format="json",
        )
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)

        self.client.force_authenticate(user2)
        r2 = self.client.post(
            self.url,
            {"items": [{"product_id": product.pk, "quantity": 3}]},
            format="json",
        )
        self.assertEqual(r2.status_code, status.HTTP_400_BAD_REQUEST)

        product.refresh_from_db()
        self.assertEqual(product.stock, 2)

    def test_duplicate_product_in_items_aggregates_qty_for_stock_check(self) -> None:
        """Одинаковый product_id в нескольких строках: суммарный qty проверяется как единое целое."""
        product = _make_product(name="Dup", node=self.node, price="20.00", stock=5)
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": product.pk, "quantity": 3},
                    {"product_id": product.pk, "quantity": 3},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("items", response.data)
        product.refresh_from_db()
        self.assertEqual(product.stock, 5)

    def test_duplicate_product_in_items_deducts_combined_qty(self) -> None:
        """Два OrderItem на один товар в одном checkout — суммарное списание корректно."""
        product = _make_product(name="Combo", node=self.node, price="10.00", stock=10)
        self.client.force_authenticate(self.user)
        response = self.client.post(
            self.url,
            {
                "items": [
                    {"product_id": product.pk, "quantity": 3},
                    {"product_id": product.pk, "quantity": 4},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        product.refresh_from_db()
        self.assertEqual(product.stock, 3)


class TestShopPayOrderView(APITestCase):
    """POST /api/v1/shop/orders/<pk>/pay/ — оплата заказа покупателем."""

    def setUp(self) -> None:
        self.user = UserFactory()
        self.other = UserFactory(username="other_payer")
        self.node = FactoryNodeFactory()
        self.product = _make_product(name="PayableProduct", node=self.node, price="500.00")

    def _create_order(self, user=None) -> Order:
        u = user or self.user
        self.client.force_authenticate(u)
        r = self.client.post(
            f"{API_V1}/shop/checkout/",
            {"items": [{"product_id": self.product.pk, "quantity": 1}]},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        payload = r.data[0] if isinstance(r.data, list) else r.data
        return Order.objects.get(pk=payload["id"])

    def _pay_url(self, order_id: int) -> str:
        return f"{API_V1}/shop/orders/{order_id}/pay/"

    def test_unauthenticated_returns_401(self) -> None:
        order = self._create_order()
        self.client.logout()
        response = self.client.post(self._pay_url(order.pk))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_pay_pending_order_returns_200_and_confirmed(self) -> None:
        order = self._create_order()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.client.force_authenticate(self.user)
        response = self.client.post(self._pay_url(order.pk))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], Order.Status.CONFIRMED)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CONFIRMED)

    def test_pay_creates_payment_attempt(self) -> None:
        from payments.models import PaymentAttempt
        order = self._create_order()
        self.client.force_authenticate(self.user)
        before = PaymentAttempt.objects.count()
        self.client.post(self._pay_url(order.pk))
        self.assertEqual(PaymentAttempt.objects.count(), before + 1)
        attempt = PaymentAttempt.objects.filter(order_id=order.pk).first()
        self.assertIsNotNone(attempt)
        self.assertEqual(attempt.status, PaymentAttempt.Status.COMPLETED)  # type: ignore[union-attr]

    def test_other_user_cannot_pay_foreign_order(self) -> None:
        order = self._create_order(self.user)
        self.client.force_authenticate(self.other)
        response = self.client.post(self._pay_url(order.pk))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_pay_nonexistent_order_returns_404(self) -> None:
        self.client.force_authenticate(self.user)
        response = self.client.post(f"{API_V1}/shop/orders/999999/pay/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_pay_already_confirmed_order_returns_400(self) -> None:
        order = self._create_order()
        order.status = Order.Status.CONFIRMED
        order.save(update_fields=["status"])
        self.client.force_authenticate(self.user)
        response = self.client.post(self._pay_url(order.pk))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("detail", response.data)

    def test_pay_shipped_order_returns_400(self) -> None:
        order = self._create_order()
        order.status = Order.Status.SHIPPED
        order.save(update_fields=["status"])
        self.client.force_authenticate(self.user)
        response = self.client.post(self._pay_url(order.pk))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_pay_response_includes_order_items(self) -> None:
        order = self._create_order()
        self.client.force_authenticate(self.user)
        response = self.client.post(self._pay_url(order.pk))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("items", response.data)
        self.assertEqual(len(response.data["items"]), 1)
        self.assertEqual(response.data["items"][0]["product_name"], "PayableProduct")

    def test_pay_response_includes_seller_node_name(self) -> None:
        order = self._create_order()
        self.client.force_authenticate(self.user)
        response = self.client.post(self._pay_url(order.pk))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("seller_node_name", response.data)

    def test_pay_amount_matches_order_total(self) -> None:
        from payments.models import PaymentAttempt
        order = self._create_order()
        self.client.force_authenticate(self.user)
        self.client.post(self._pay_url(order.pk))
        attempt = PaymentAttempt.objects.filter(order_id=order.pk).first()
        self.assertIsNotNone(attempt)
        self.assertEqual(attempt.amount, order.total_amount)  # type: ignore[union-attr]


class TestOrderStatusNotification(APITestCase):
    """Тесты email-уведомлений при смене статуса заказа."""

    def setUp(self) -> None:
        self.user = UserFactory()
        self.node = FactoryNodeFactory()
        self.product = _make_product(name="NotifProduct", node=self.node, price="100.00")

    def _create_order(self) -> Order:
        self.client.force_authenticate(self.user)
        r = self.client.post(
            f"{API_V1}/shop/checkout/",
            {"items": [{"product_id": self.product.pk, "quantity": 1}]},
            format="json",
        )
        payload = r.data[0] if isinstance(r.data, list) else r.data
        return Order.objects.get(pk=payload["id"])

    def test_pay_sends_confirmation_email(self) -> None:
        order = self._create_order()
        self.client.force_authenticate(self.user)
        with patch("network.services.order_notifications.send_mail") as mock_send:
            with self.captureOnCommitCallbacks(execute=True):
                self.client.post(f"{API_V1}/shop/orders/{order.pk}/pay/")
        mock_send.assert_called_once()
        call_kwargs = mock_send.call_args
        subject = call_kwargs[1]["subject"] if call_kwargs[1] else call_kwargs[0][0]
        self.assertIn(str(order.pk), subject)

    def test_status_change_email_not_sent_on_create(self) -> None:
        with patch("network.services.order_notifications.send_mail") as mock_send:
            with self.captureOnCommitCallbacks(execute=True):
                self._create_order()
        mock_send.assert_not_called()

    def test_status_change_no_email_when_status_unchanged(self) -> None:
        order = self._create_order()
        with patch("network.services.order_notifications.send_mail") as mock_send:
            with self.captureOnCommitCallbacks(execute=True):
                order.note = "Updated note"
                order.save(update_fields=["note"])
        mock_send.assert_not_called()

    def test_status_change_email_sent_for_shipped(self) -> None:
        order = self._create_order()
        order.status = Order.Status.CONFIRMED
        order.save(update_fields=["status"])
        with patch("network.services.order_notifications.send_mail") as mock_send:
            with self.captureOnCommitCallbacks(execute=True):
                order.status = Order.Status.SHIPPED
                order.save(update_fields=["status"])
        mock_send.assert_called_once()

    def test_status_change_email_sent_for_delivered(self) -> None:
        order = self._create_order()
        order.status = Order.Status.CONFIRMED
        order.save(update_fields=["status"])
        order.status = Order.Status.SHIPPED
        order.save(update_fields=["status"])
        with patch("network.services.order_notifications.send_mail") as mock_send:
            with self.captureOnCommitCallbacks(execute=True):
                order.status = Order.Status.DELIVERED
                order.save(update_fields=["status"])
        mock_send.assert_called_once()

    def test_no_email_when_buyer_has_no_email(self) -> None:
        user_no_email = UserFactory(username="no_email_user", email="")
        self.client.force_authenticate(user_no_email)
        r = self.client.post(
            f"{API_V1}/shop/checkout/",
            {"items": [{"product_id": self.product.pk, "quantity": 1}]},
            format="json",
        )
        payload = r.data[0] if isinstance(r.data, list) else r.data
        order = Order.objects.get(pk=payload["id"])
        with patch("network.services.order_notifications.send_mail") as mock_send:
            with self.captureOnCommitCallbacks(execute=True):
                order.status = Order.Status.CONFIRMED
                order.save(update_fields=["status"])
        mock_send.assert_not_called()


class TestStockDeductionConcurrent(TransactionTestCase):
    """
    Реальный конкурентный тест: два параллельных checkout на один SKU.

    Использует TransactionTestCase (транзакции реально коммитятся), поэтому
    select_for_update() блокирует второй поток до завершения первого, что
    обеспечивает корректное списание без oversell.
    """

    def test_concurrent_checkout_select_for_update_prevents_oversell(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(
            name="Hot Item",
            network_node=node,
            price=Decimal("100.00"),
            currency="RUB",
            stock=5,
            release_date=date(2024, 1, 1),
        )
        user1 = UserFactory(username="concurrent_u1")
        user2 = UserFactory(username="concurrent_u2")

        results: list[int] = []
        errors: list[Exception] = []

        def do_checkout(user: User) -> None:
            client = APIClient()
            client.force_authenticate(user)
            try:
                r = client.post(
                    f"{API_V1}/shop/checkout/",
                    {"items": [{"product_id": product.pk, "quantity": 4}]},
                    format="json",
                )
                results.append(r.status_code)
            except Exception as e:
                errors.append(e)

        t1 = threading.Thread(target=do_checkout, args=(user1,))
        t2 = threading.Thread(target=do_checkout, args=(user2,))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        self.assertFalse(errors, f"Thread exceptions: {errors}")
        statuses = sorted(results)
        self.assertIn(status.HTTP_201_CREATED, statuses, "Хотя бы один должен успешно оформиться")
        self.assertIn(status.HTTP_400_BAD_REQUEST, statuses, "Один должен получить отказ из-за нехватки")
        product.refresh_from_db()
        self.assertEqual(product.stock, 1, "Списано ровно 4 штуки (не 8)")
