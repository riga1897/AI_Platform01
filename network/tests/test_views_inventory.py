"""
Тесты фильтров для эндпоинта Inventory (InventoryFilter).

Покрывают фильтрацию по:
  - node   — NumberFilter на node__id
  - product — NumberFilter на product__id
  - low_stock — BooleanFilter (quantity <= min_stock_level)

Регрессия на любом из этих фильтров приводит к явному упавшему тесту.
"""

from __future__ import annotations

from typing import cast

from rest_framework import status
from rest_framework.test import APITestCase

from network.models import Inventory, NetworkNode, Product
from network.tests.factories import FactoryNodeFactory, ProductFactory, UserFactory

API_V1 = "/api/v1"


class TestInventoryFilterByNode(APITestCase):
    """Фильтр ?node=<id> возвращает только записи, принадлежащие этому узлу."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = UserFactory(is_active=True)
        cls.node_a = cast(NetworkNode, FactoryNodeFactory())
        cls.node_b = cast(NetworkNode, FactoryNodeFactory())
        cls.product_a = cast(Product, ProductFactory(network_node=cls.node_a))
        cls.product_b = cast(Product, ProductFactory(network_node=cls.node_b))
        cls.inv_a = Inventory.objects.create(node=cls.node_a, product=cls.product_a, quantity=10)
        cls.inv_b = Inventory.objects.create(node=cls.node_b, product=cls.product_b, quantity=5)

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_filter_by_node_includes_matching_record(self) -> None:
        response = self.client.get(f"{API_V1}/inventory/", {"node": self.node_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.inv_a.pk, ids)

    def test_filter_by_node_excludes_other_nodes(self) -> None:
        response = self.client.get(f"{API_V1}/inventory/", {"node": self.node_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(self.inv_b.pk, ids)

    def test_filter_by_node_nonexistent_returns_empty_list(self) -> None:
        response = self.client.get(f"{API_V1}/inventory/", {"node": 999999})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)


class TestInventoryFilterByProduct(APITestCase):
    """Фильтр ?product=<id> возвращает только записи с этим продуктом."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = UserFactory(is_active=True)
        cls.node_a = cast(NetworkNode, FactoryNodeFactory())
        cls.node_b = cast(NetworkNode, FactoryNodeFactory())
        cls.product_a = cast(Product, ProductFactory(network_node=cls.node_a))
        cls.product_b = cast(Product, ProductFactory(network_node=cls.node_b))
        cls.inv_a = Inventory.objects.create(node=cls.node_a, product=cls.product_a, quantity=20)
        cls.inv_b = Inventory.objects.create(node=cls.node_b, product=cls.product_b, quantity=8)

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_filter_by_product_includes_matching_record(self) -> None:
        response = self.client.get(f"{API_V1}/inventory/", {"product": self.product_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.inv_a.pk, ids)

    def test_filter_by_product_excludes_other_products(self) -> None:
        response = self.client.get(f"{API_V1}/inventory/", {"product": self.product_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(self.inv_b.pk, ids)

    def test_filter_by_product_nonexistent_returns_empty_list(self) -> None:
        response = self.client.get(f"{API_V1}/inventory/", {"product": 999999})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)


class TestInventoryFilterLowStock(APITestCase):
    """Фильтр ?low_stock=true возвращает только записи, где quantity <= min_stock_level."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = UserFactory(is_active=True)
        cls.node = cast(NetworkNode, FactoryNodeFactory())

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_inventory(self, quantity: int, min_stock_level: int) -> Inventory:
        product = cast(Product, ProductFactory(network_node=self.node))
        return Inventory.objects.create(
            node=self.node,
            product=product,
            quantity=quantity,
            min_stock_level=min_stock_level,
        )

    def test_low_stock_true_includes_record_below_minimum(self) -> None:
        """quantity < min_stock_level → должен попасть в выборку."""
        low_inv = self._make_inventory(quantity=2, min_stock_level=10)
        response = self.client.get(f"{API_V1}/inventory/", {"low_stock": "true"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(low_inv.pk, ids)

    def test_low_stock_true_includes_record_equal_to_minimum(self) -> None:
        """quantity == min_stock_level (граничное условие <=) → должен попасть."""
        exact_inv = self._make_inventory(quantity=5, min_stock_level=5)
        response = self.client.get(f"{API_V1}/inventory/", {"low_stock": "true"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(exact_inv.pk, ids)

    def test_low_stock_true_excludes_record_above_minimum(self) -> None:
        """quantity > min_stock_level → не должен попасть в выборку."""
        ok_inv = self._make_inventory(quantity=50, min_stock_level=5)
        response = self.client.get(f"{API_V1}/inventory/", {"low_stock": "true"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(ok_inv.pk, ids)

    def test_low_stock_true_separates_low_from_ok_in_same_response(self) -> None:
        """Одновременно: low_inv попадает, ok_inv не попадает."""
        low_inv = self._make_inventory(quantity=1, min_stock_level=10)
        ok_inv = self._make_inventory(quantity=100, min_stock_level=5)
        response = self.client.get(f"{API_V1}/inventory/", {"low_stock": "true"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(low_inv.pk, ids)
        self.assertNotIn(ok_inv.pk, ids)

    def test_low_stock_false_does_not_restrict_results(self) -> None:
        """low_stock=false — фильтр не применяется, оба типа записей видны."""
        low_inv = self._make_inventory(quantity=1, min_stock_level=10)
        ok_inv = self._make_inventory(quantity=100, min_stock_level=5)
        response = self.client.get(f"{API_V1}/inventory/", {"low_stock": "false"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(low_inv.pk, ids)
        self.assertIn(ok_inv.pk, ids)
