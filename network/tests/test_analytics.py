"""
Тесты GET /api/v1/analytics/franchise-summary/ — KPI по узлам сети.

Покрывают:
- permissions (401 / 403 / 200);
- пустую сеть (нет узлов);
- узел без заказов (revenue=0, top_products=[]);
- агрегацию выручки и количества заказов;
- фильтрацию только по статусам CONFIRMED/SHIPPED/DELIVERED;
- топ-3 товара по количеству и суммарной выручке;
- параметр ?node_id=<id> (один узел в ответе);
- сортировку узлов по hierarchy_level + name.

ВНИМАНИЕ: RetailNetworkFactory автоматически создаёт supplier (Factory),
поэтому каждый retail-узел приносит в БД ещё и завод. Все тесты ниже либо
явно передают ?node_id=<id> в API, либо ищут нужный узел по pk в response,
а не позиционно.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import (
    NetworkNode,
    Order,
    OrderItem,
    Product,
    UserProfile,
)
from network.tests.factories import (
    FactoryNodeFactory,
    ProductFactory,
    RetailNetworkFactory,
    UserFactory,
)

API_V1 = "/api/v1"


def _node_by_id(response_data: dict[str, Any], node_id: int) -> dict[str, Any]:
    """Находит узел в ответе по pk — не зависит от порядка/числа узлов в сети."""
    for node in response_data["nodes"]:
        if node["node_id"] == node_id:
            return node  # type: ignore[no-any-return]
    raise AssertionError(f"node_id={node_id} not found in response: {response_data}")


class TestFranchiseSummaryPermissions(APITestCase):
    """Permissions matrix для GET /api/v1/analytics/franchise-summary/."""

    def setUp(self) -> None:
        self.url = f"{API_V1}/analytics/franchise-summary/"

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_returns_403(self) -> None:
        """CUSTOMER без is_staff не получает доступ к KPI франшизы."""
        customer = User.objects.create_user(
            username="customer_kpi",
            email="customer_kpi@example.com",
            password="pass12345",
            is_staff=False,
        )
        UserProfile.objects.filter(user=customer).update(
            account_type=UserProfile.AccountType.CUSTOMER
        )
        self.client.force_authenticate(user=customer)  # type: ignore[arg-type]
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_returns_200(self) -> None:
        employee = UserFactory()  # is_staff=True
        self.client.force_authenticate(user=employee)  # type: ignore[arg-type]
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class TestFranchiseSummaryAggregates(APITestCase):
    """Агрегация revenue / order_count / avg_order_value / top_products."""

    def setUp(self) -> None:
        self.url = f"{API_V1}/analytics/franchise-summary/"
        self.employee = UserFactory()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]

    # -- Граничные случаи -------------------------------------------------

    def test_empty_network_returns_empty_list(self) -> None:
        """Нет узлов в сети — корректный пустой ответ, без 500."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["nodes"], [])
        self.assertEqual(response.data["total"], 0)

    def test_node_without_orders_returns_zero_revenue(self) -> None:
        """
        Узел без заказов: revenue=0.0, order_count=0, top_products=[].

        Регрессионный тест на FieldError 'mixed types Decimal+Integer'
        в Coalesce(Sum(...), 0) при пустом aggregate в Django 6.
        """
        node = RetailNetworkFactory(name="Пустая точка")

        response = self.client.get(self.url, {"node_id": node.pk})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total"], 1)
        node_data = response.data["nodes"][0]
        self.assertEqual(node_data["node_id"], node.pk)
        self.assertEqual(node_data["revenue"], 0.0)
        self.assertEqual(node_data["order_count"], 0)
        self.assertEqual(node_data["avg_order_value"], 0.0)
        self.assertEqual(node_data["top_products"], [])

    # -- Базовая агрегация ------------------------------------------------

    def test_revenue_and_order_count_aggregated(self) -> None:
        node = RetailNetworkFactory(name="Точка-А")

        Order.objects.create(
            buyer=self.employee,
            seller_node=node,
            status=Order.Status.CONFIRMED,
            total_amount=Decimal("100.00"),
        )
        Order.objects.create(
            buyer=self.employee,
            seller_node=node,
            status=Order.Status.SHIPPED,
            total_amount=Decimal("200.00"),
        )
        Order.objects.create(
            buyer=self.employee,
            seller_node=node,
            status=Order.Status.DELIVERED,
            total_amount=Decimal("300.00"),
        )

        response = self.client.get(self.url, {"node_id": node.pk})
        node_data = response.data["nodes"][0]

        self.assertEqual(node_data["revenue"], 600.0)
        self.assertEqual(node_data["order_count"], 3)
        self.assertEqual(node_data["avg_order_value"], 200.0)

    def test_pending_and_cancelled_orders_excluded(self) -> None:
        """В KPI идут только CONFIRMED/SHIPPED/DELIVERED."""
        node = RetailNetworkFactory(name="Точка-фильтр")

        # Эти попадают:
        Order.objects.create(
            buyer=self.employee,
            seller_node=node,
            status=Order.Status.CONFIRMED,
            total_amount=Decimal("100.00"),
        )
        # Эти не должны попасть:
        Order.objects.create(
            buyer=self.employee,
            seller_node=node,
            status=Order.Status.PENDING,
            total_amount=Decimal("9999.00"),
        )
        Order.objects.create(
            buyer=self.employee,
            seller_node=node,
            status=Order.Status.CANCELLED,
            total_amount=Decimal("9999.00"),
        )

        response = self.client.get(self.url, {"node_id": node.pk})
        node_data = response.data["nodes"][0]

        self.assertEqual(node_data["revenue"], 100.0)
        self.assertEqual(node_data["order_count"], 1)

    def test_orders_for_other_nodes_not_counted(self) -> None:
        """Заказы соседнего узла не должны течь в KPI текущего."""
        node_a = RetailNetworkFactory(name="Узел-А")
        node_b = RetailNetworkFactory(name="Узел-Б")

        Order.objects.create(
            buyer=self.employee,
            seller_node=node_a,
            status=Order.Status.DELIVERED,
            total_amount=Decimal("500.00"),
        )
        Order.objects.create(
            buyer=self.employee,
            seller_node=node_b,
            status=Order.Status.DELIVERED,
            total_amount=Decimal("999.00"),
        )

        response = self.client.get(self.url)

        self.assertEqual(_node_by_id(response.data, node_a.pk)["revenue"], 500.0)
        self.assertEqual(_node_by_id(response.data, node_b.pk)["revenue"], 999.0)


class TestFranchiseSummaryTopProducts(APITestCase):
    """Топ-3 товара по количеству продаж и совокупной выручке."""

    def setUp(self) -> None:
        self.url = f"{API_V1}/analytics/franchise-summary/"
        self.employee = UserFactory()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        self.node = RetailNetworkFactory(name="Точка-топ")

    def _make_order_with_item(
        self,
        product: Product,
        qty: int,
        unit_price: str,
        order_status: str = Order.Status.DELIVERED,
    ) -> None:
        order = Order.objects.create(
            buyer=self.employee,
            seller_node=self.node,
            status=order_status,
            total_amount=Decimal(unit_price) * qty,
        )
        OrderItem.objects.create(
            order=order,
            product=product,
            quantity=qty,
            unit_price=Decimal(unit_price),
        )

    def test_top_products_sorted_by_quantity(self) -> None:
        p1 = ProductFactory(name="Товар-1", network_node=self.node)
        p2 = ProductFactory(name="Товар-2", network_node=self.node)
        p3 = ProductFactory(name="Товар-3", network_node=self.node)

        self._make_order_with_item(p1, qty=10, unit_price="50.00")
        self._make_order_with_item(p2, qty=5, unit_price="100.00")
        self._make_order_with_item(p3, qty=2, unit_price="200.00")

        response = self.client.get(self.url, {"node_id": self.node.pk})
        top = response.data["nodes"][0]["top_products"]

        self.assertEqual(len(top), 3)
        self.assertEqual(top[0]["product_id"], p1.pk)
        self.assertEqual(top[0]["product_name"], "Товар-1")
        self.assertEqual(top[0]["total_qty"], 10)
        self.assertEqual(top[0]["total_revenue"], 500.0)

        self.assertEqual(top[1]["product_id"], p2.pk)
        self.assertEqual(top[1]["total_qty"], 5)
        self.assertEqual(top[1]["total_revenue"], 500.0)

        self.assertEqual(top[2]["product_id"], p3.pk)
        self.assertEqual(top[2]["total_qty"], 2)
        self.assertEqual(top[2]["total_revenue"], 400.0)

    def test_top_products_limited_to_three(self) -> None:
        for i in range(5):
            p = ProductFactory(name=f"Товар-{i}", network_node=self.node)
            self._make_order_with_item(p, qty=10 - i, unit_price="100.00")

        response = self.client.get(self.url, {"node_id": self.node.pk})
        top = response.data["nodes"][0]["top_products"]

        self.assertEqual(len(top), 3)
        self.assertEqual([t["product_name"] for t in top], ["Товар-0", "Товар-1", "Товар-2"])

    def test_top_products_excludes_pending_orders(self) -> None:
        """OrderItem из PENDING-заказов не попадает в top_products."""
        p_visible = ProductFactory(name="Виден", network_node=self.node)
        p_hidden = ProductFactory(name="Спрятан", network_node=self.node)

        self._make_order_with_item(p_visible, qty=1, unit_price="100.00")
        self._make_order_with_item(p_hidden, qty=999, unit_price="100.00",
                                   order_status=Order.Status.PENDING)

        response = self.client.get(self.url, {"node_id": self.node.pk})
        top = response.data["nodes"][0]["top_products"]

        self.assertEqual(len(top), 1)
        self.assertEqual(top[0]["product_name"], "Виден")
        self.assertEqual(top[0]["total_qty"], 1)


class TestFranchiseSummaryFilterAndOrdering(APITestCase):
    """Параметр ?node_id и сортировка узлов в ответе."""

    def setUp(self) -> None:
        self.url = f"{API_V1}/analytics/franchise-summary/"
        self.employee = UserFactory()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]

    def test_filter_by_node_id_returns_single_node(self) -> None:
        wanted = RetailNetworkFactory(name="Нужный")
        RetailNetworkFactory(name="Другой-1")
        RetailNetworkFactory(name="Другой-2")

        response = self.client.get(self.url, {"node_id": wanted.pk})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total"], 1)
        self.assertEqual(response.data["nodes"][0]["node_id"], wanted.pk)
        self.assertEqual(response.data["nodes"][0]["node_name"], "Нужный")

    def test_filter_by_unknown_node_id_returns_empty(self) -> None:
        RetailNetworkFactory(name="Существующий")
        response = self.client.get(self.url, {"node_id": 999999})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["nodes"], [])

    def test_nodes_ordered_by_hierarchy_then_name(self) -> None:
        """
        Завод (hierarchy_level=0) идёт раньше розничной сети (1) и ИП (>=1).
        Внутри одного уровня — сортировка по name.
        """
        # Создаём явные заводы.
        f_z = FactoryNodeFactory(name="Завод-Я")
        f_a = FactoryNodeFactory(name="Завод-А")
        # Явно задаём supplier, чтобы фабрика не создала дополнительный завод
        # со случайным именем, которое зависит от collation БД при сортировке.
        retail = RetailNetworkFactory(name="Розница-А", supplier=f_a)

        response = self.client.get(self.url)
        nodes = response.data["nodes"]
        # Все заводы должны идти строго раньше любого retail-узла.
        first_retail_idx = next(
            i for i, n in enumerate(nodes)
            if n["node_type"] == NetworkNode.NodeType.RETAIL_NETWORK
        )
        factory_indices = [
            i for i, n in enumerate(nodes)
            if n["node_type"] == NetworkNode.NodeType.FACTORY
        ]
        for fi in factory_indices:
            self.assertLess(fi, first_retail_idx,
                            "Заводы должны идти раньше розничных сетей в ответе")
        # Среди заводов: Завод-А раньше Завод-Я (alphabetical by name).
        factory_names = [nodes[i]["node_name"] for i in factory_indices]
        self.assertEqual(factory_names, sorted(factory_names))
        self.assertIn("Завод-А", factory_names)
        self.assertIn("Завод-Я", factory_names)
        # И сам retail тоже присутствует.
        self.assertEqual(_node_by_id(response.data, retail.pk)["node_name"], "Розница-А")
        # Хотя бы один из явных заводов в ответе:
        self.assertIn(f_a.pk, [n["node_id"] for n in nodes])
        self.assertIn(f_z.pk, [n["node_id"] for n in nodes])

    def test_node_metadata_in_response(self) -> None:
        """Ответ содержит node_type, hierarchy_level, city — для UI-фильтров."""
        node = RetailNetworkFactory(name="Метадата-Точка", city="Казань")

        response = self.client.get(self.url, {"node_id": node.pk})
        node_data = response.data["nodes"][0]

        self.assertEqual(node_data["node_type"], NetworkNode.NodeType.RETAIL_NETWORK)
        self.assertEqual(node_data["city"], "Казань")
        # hierarchy_level вычисляется по supplier (factory→0, retail→1).
        self.assertGreaterEqual(node_data["hierarchy_level"], 1)


class TestFranchiseSummaryDecimalRegression(APITestCase):
    """
    Регрессионные тесты на Django-6 баги, исправленные в analytics.py:

    1. Coalesce(Sum("total_amount"), 0) → FieldError mixed types
       → заменено на Coalesce(..., Value(Decimal("0"), output_field=DecimalField()))

    2. .values(product_id=F("product__id")) → ValueError annotation conflicts with field
       → заменено на .values("product_id", "product__name")
    """

    def setUp(self) -> None:
        self.url = f"{API_V1}/analytics/franchise-summary/"
        self.employee = UserFactory()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]

    def test_zero_revenue_returns_decimal_compatible_zero(self) -> None:
        """Узел без заказов отдаёт revenue=0.0, не падает с FieldError."""
        node = RetailNetworkFactory(name="Без-заказов")
        response = self.client.get(self.url, {"node_id": node.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["nodes"][0]["revenue"], 0.0)

    def test_top_products_uses_underscore_path_keys(self) -> None:
        """
        product_id и product__name отдаются под человеческими именами в ответе:
        product_id остаётся, product__name → product_name.
        """
        node = RetailNetworkFactory(name="Узел-keys")
        product = ProductFactory(name="Уникальный-товар", network_node=node)

        order = Order.objects.create(
            buyer=self.employee,
            seller_node=node,
            status=Order.Status.DELIVERED,
            total_amount=Decimal("100.00"),
        )
        OrderItem.objects.create(
            order=order,
            product=product,
            quantity=3,
            unit_price=Decimal("100.00"),
        )

        response = self.client.get(self.url, {"node_id": node.pk})
        top = response.data["nodes"][0]["top_products"][0]

        self.assertIn("product_id", top)
        self.assertIn("product_name", top)
        self.assertNotIn("product__name", top)
        self.assertEqual(top["product_id"], product.pk)
        self.assertEqual(top["product_name"], "Уникальный-товар")
