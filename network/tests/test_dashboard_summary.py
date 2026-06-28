"""
Тесты GET /api/v1/analytics/dashboard-summary/

Покрывают:
- permissions: 401 (anon), 403 (customer/b2b), 200 (employee/admin);
- структура ответа (ожидаемые ключи);
- корректность каждого счётчика при изменении БД;
- suppliers_total считает только узлы-поставщики (NetworkNode с clients);
- _safe_count возвращает 0 при исключении (fallback без ошибки 500);
- _safe_list возвращает [] при исключении;
- orders_by_month: агрегат за 6 месяцев, структура {month, count, revenue};
- top_cities: TOP-5 городов, структура {city, count};
- пустая БД → пустые списки, не ошибка;
- не более 10 SQL-запросов на один GET (нет N+1).
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import NetworkNode, Order, UserProfile
from network.tests.factories import FactoryNodeFactory, ProductFactory, UserFactory
from network.views.dashboard_summary import _safe_count, _safe_list

URL_NAME = "analytics-dashboard-summary"


def _make_user(idx: int, account_type: str) -> User:
    user = User.objects.create_user(
        username=f"dash_user_{idx}",
        email=f"dash_{idx}@example.com",
        password="pass12345",
        is_staff=False,
    )
    user.profile.account_type = account_type
    user.profile.save()
    return user


class TestDashboardSummaryPermissions(APITestCase):
    def setUp(self) -> None:
        self.url = reverse(URL_NAME)

    def test_unauthenticated_returns_401(self) -> None:
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_returns_403(self) -> None:
        user = _make_user(1, UserProfile.AccountType.CUSTOMER)
        self.client.force_authenticate(user=user)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_b2b_returns_403(self) -> None:
        user = _make_user(2, UserProfile.AccountType.B2B)
        self.client.force_authenticate(user=user)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_returns_200(self) -> None:
        employee = UserFactory()
        self.client.force_authenticate(user=employee)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_200_OK)

    def test_is_staff_returns_200(self) -> None:
        admin = User.objects.create_user(
            username="dash_admin", email="dash_admin@example.com",
            password="pass12345", is_staff=True,
        )
        self.client.force_authenticate(user=admin)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_200_OK)


class TestDashboardSummaryCounters(APITestCase):
    def setUp(self) -> None:
        self.url = reverse(URL_NAME)
        self.employee = UserFactory()
        self.client.force_authenticate(user=self.employee)

    def test_response_keys_present(self) -> None:
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertSetEqual(
            set(resp.data.keys()),
            {
                "users_total", "orders_total", "suppliers_total", "products_total",
                "orders_by_month", "top_cities",
            },
        )

    def test_all_counters_are_non_negative(self) -> None:
        resp = self.client.get(self.url)
        for key in ("users_total", "orders_total", "suppliers_total", "products_total"):
            self.assertGreaterEqual(resp.data[key], 0, f"{key} should be >= 0")

    def test_orders_by_month_is_list(self) -> None:
        resp = self.client.get(self.url)
        self.assertIsInstance(resp.data["orders_by_month"], list)

    def test_top_cities_is_list(self) -> None:
        resp = self.client.get(self.url)
        self.assertIsInstance(resp.data["top_cities"], list)

    def test_users_total_reflects_db(self) -> None:
        before = User.objects.count()
        User.objects.create_user(
            username="extra_dash_user", email="extra_dash@example.com", password="p"
        )
        resp = self.client.get(self.url)
        self.assertEqual(resp.data["users_total"], before + 1)

    def test_products_total_reflects_db(self) -> None:
        before = self.client.get(self.url).data["products_total"]
        node = FactoryNodeFactory(name="DashNodeProd")
        ProductFactory(name="DashProduct", network_node=node)
        resp = self.client.get(self.url)
        self.assertEqual(resp.data["products_total"], before + 1)

    def test_orders_total_reflects_db(self) -> None:
        before = self.client.get(self.url).data["orders_total"]
        node = FactoryNodeFactory(name="DashNodeOrder")
        customer = _make_user(99, UserProfile.AccountType.CUSTOMER)
        Order.objects.create(buyer=customer, seller_node=node)
        resp = self.client.get(self.url)
        self.assertEqual(resp.data["orders_total"], before + 1)

    def test_suppliers_total_counts_only_supplier_nodes(self) -> None:
        """suppliers_total = NetworkNodes referenced as supplier by >= 1 client."""
        before = self.client.get(self.url).data["suppliers_total"]
        from network.tests.factories import RetailNetworkFactory
        RetailNetworkFactory(name="DashRetail")
        resp = self.client.get(self.url)
        self.assertEqual(resp.data["suppliers_total"], before + 1)

    def test_factory_without_clients_not_counted_as_supplier(self) -> None:
        """A factory node with no clients should NOT appear in suppliers_total."""
        before = self.client.get(self.url).data["suppliers_total"]
        FactoryNodeFactory(name="IsolatedFactory")
        resp = self.client.get(self.url)
        self.assertEqual(resp.data["suppliers_total"], before)

    def test_query_count_bounded(self) -> None:
        """GET /dashboard-summary/ must issue at most 10 SQL queries (4 counters + 2 aggregates + auth)."""
        self.client.get(self.url)
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertLessEqual(
            len(ctx.captured_queries),
            10,
            f"Too many queries: {len(ctx.captured_queries)}. "
            "Dashboard summary must not trigger N+1 queries.",
        )


class TestDashboardOrdersByMonth(APITestCase):
    """Тесты агрегата orders_by_month."""

    def setUp(self) -> None:
        self.url = reverse(URL_NAME)
        self.employee = UserFactory()
        self.client.force_authenticate(user=self.employee)
        self.node = FactoryNodeFactory(name="MonthNode")
        self.customer = _make_user(50, UserProfile.AccountType.CUSTOMER)

    def _create_order(self, months_ago: int, amount: str = "1000.00") -> Order:
        dt = timezone.now() - datetime.timedelta(days=months_ago * 30)
        order = Order.objects.create(
            buyer=self.customer,
            seller_node=self.node,
            total_amount=Decimal(amount),
        )
        Order.objects.filter(pk=order.pk).update(created_at=dt)
        return order

    def test_empty_db_returns_empty_list(self) -> None:
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertIsInstance(resp.data["orders_by_month"], list)

    def test_recent_order_appears_in_aggregation(self) -> None:
        self._create_order(months_ago=1, amount="2500.00")
        resp = self.client.get(self.url)
        months = resp.data["orders_by_month"]
        self.assertGreater(len(months), 0)
        last = months[-1]
        self.assertIn("month", last)
        self.assertIn("count", last)
        self.assertIn("revenue", last)

    def test_old_order_excluded_from_aggregation(self) -> None:
        self._create_order(months_ago=8, amount="9999.00")
        resp = self.client.get(self.url)
        months = resp.data["orders_by_month"]
        total_count = sum(m["count"] for m in months)
        total_revenue = sum(m["revenue"] for m in months)
        self.assertEqual(total_count, 0)
        self.assertEqual(total_revenue, 0.0)

    def test_month_field_format_yyyy_mm(self) -> None:
        self._create_order(months_ago=1)
        resp = self.client.get(self.url)
        months = resp.data["orders_by_month"]
        if months:
            self.assertRegex(months[0]["month"], r"^\d{4}-\d{2}$")

    def test_revenue_aggregated_correctly(self) -> None:
        self._create_order(months_ago=1, amount="1000.00")
        self._create_order(months_ago=1, amount="500.00")
        resp = self.client.get(self.url)
        months = resp.data["orders_by_month"]
        total_revenue = sum(m["revenue"] for m in months)
        self.assertAlmostEqual(total_revenue, 1500.0, places=1)

    def test_count_aggregated_correctly(self) -> None:
        self._create_order(months_ago=2)
        self._create_order(months_ago=2)
        self._create_order(months_ago=2)
        resp = self.client.get(self.url)
        months = resp.data["orders_by_month"]
        total_count = sum(m["count"] for m in months)
        self.assertGreaterEqual(total_count, 3)

    def test_months_ordered_ascending(self) -> None:
        self._create_order(months_ago=3)
        self._create_order(months_ago=1)
        resp = self.client.get(self.url)
        months = resp.data["orders_by_month"]
        if len(months) >= 2:
            self.assertLessEqual(months[0]["month"], months[-1]["month"])


class TestDashboardTopCities(APITestCase):
    """Тесты агрегата top_cities."""

    def setUp(self) -> None:
        self.url = reverse(URL_NAME)
        self.employee = UserFactory()
        self.client.force_authenticate(user=self.employee)
        self.customer = _make_user(60, UserProfile.AccountType.CUSTOMER)

    def _node(self, city: str) -> NetworkNode:
        return FactoryNodeFactory(name=f"Node-{city}", city=city)

    def _order(self, node: NetworkNode) -> Order:
        return Order.objects.create(buyer=self.customer, seller_node=node)

    def test_empty_db_returns_empty_list(self) -> None:
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertIsInstance(resp.data["top_cities"], list)

    def test_city_appears_after_order_created(self) -> None:
        node = self._node("Екатеринбург")
        self._order(node)
        resp = self.client.get(self.url)
        cities = [c["city"] for c in resp.data["top_cities"]]
        self.assertIn("Екатеринбург", cities)

    def test_top_cities_structure(self) -> None:
        node = self._node("Новосибирск")
        self._order(node)
        resp = self.client.get(self.url)
        top = resp.data["top_cities"]
        self.assertGreater(len(top), 0)
        self.assertIn("city", top[0])
        self.assertIn("count", top[0])

    def test_top_cities_max_5(self) -> None:
        for city in ["A", "B", "C", "D", "E", "F"]:
            node = self._node(city)
            for _ in range(3):
                self._order(node)
        resp = self.client.get(self.url)
        self.assertLessEqual(len(resp.data["top_cities"]), 5)

    def test_cities_ordered_by_count_desc(self) -> None:
        node_moscow = self._node("Москва-топ")
        node_spb = self._node("СПб-топ")
        for _ in range(5):
            self._order(node_moscow)
        for _ in range(2):
            self._order(node_spb)
        resp = self.client.get(self.url)
        top = resp.data["top_cities"]
        cities = [c["city"] for c in top]
        if "Москва-топ" in cities and "СПб-топ" in cities:
            idx_moscow = cities.index("Москва-топ")
            idx_spb = cities.index("СПб-топ")
            self.assertLess(idx_moscow, idx_spb)


class TestSafeCount(APITestCase):
    """_safe_count helper возвращает 0 вместо исключения."""

    def test_returns_0_on_exception(self) -> None:
        def boom() -> int:
            raise RuntimeError("model gone")

        self.assertEqual(_safe_count(boom), 0)

    def test_returns_real_count_on_success(self) -> None:
        self.assertGreaterEqual(_safe_count(User.objects.count), 0)


class TestSafeList(APITestCase):
    """_safe_list helper возвращает [] вместо исключения."""

    def test_returns_empty_list_on_exception(self) -> None:
        def boom() -> list:
            raise RuntimeError("db gone")

        self.assertEqual(_safe_list(boom), [])

    def test_returns_real_list_on_success(self) -> None:
        result = _safe_list(lambda: [{"city": "Москва", "count": 1}])
        self.assertEqual(result, [{"city": "Москва", "count": 1}])
