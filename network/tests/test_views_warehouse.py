"""
Тесты ViewSet'ов для складского учёта (network.views.warehouse).

Покрывают: list, retrieve, create, update, partial_update, delete для Inventory,
а также list и retrieve (только чтение) для StockMovement,
фильтрацию (InventoryFilter),
плюс проверки прав доступа (неаутентифицированный → 401).

Используют APITestCase для совместимости с python manage.py test и pytest.

Оптимизация: дорогостоящие объекты (UserFactory, FactoryNodeFactory, ProductFactory)
создаются в setUpTestData() один раз на весь класс, а не на каждый тест.
"""

from __future__ import annotations

from typing import cast

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import Inventory, NetworkNode, Product, StockMovement
from network.tests.factories import FactoryNodeFactory, ProductFactory, UserFactory

API_V1 = "/api/v1"


# ---------------------------------------------------------------------------
# InventoryViewSet
# ---------------------------------------------------------------------------


class TestInventoryViewSetList(APITestCase):
    """Тесты операции list для InventoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_inventory(self, quantity: int = 10) -> Inventory:
        product = cast(Product, ProductFactory(network_node=self.node))
        return Inventory.objects.create(node=self.node, product=product, quantity=quantity)

    def test_list_returns_200(self) -> None:
        response = self.client.get(f"{API_V1}/inventory/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_returns_all_inventory_records(self) -> None:
        self._make_inventory()
        self._make_inventory()

        response = self.client.get(f"{API_V1}/inventory/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 2)

    def test_list_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/inventory/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_list_inactive_user_returns_403(self) -> None:
        inactive = cast(User, UserFactory(is_active=False))
        self.client.force_authenticate(user=inactive)
        response = self.client.get(f"{API_V1}/inventory/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_response_contains_expected_fields(self) -> None:
        self._make_inventory()
        response = self.client.get(f"{API_V1}/inventory/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        record = response.data[0]
        self.assertIn("id", record)
        self.assertIn("node", record)
        self.assertIn("product", record)
        self.assertIn("quantity", record)
        self.assertIn("is_low_stock", record)


class TestInventoryViewSetRetrieve(APITestCase):
    """Тесты операции retrieve для InventoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.product = cast(Product, ProductFactory(network_node=cls.node))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_inventory(self, quantity: int = 10) -> Inventory:
        return Inventory.objects.create(node=self.node, product=self.product, quantity=quantity)

    def test_retrieve_returns_200(self) -> None:
        inv = self._make_inventory()
        response = self.client.get(f"{API_V1}/inventory/{inv.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_retrieve_returns_correct_record(self) -> None:
        inv = self._make_inventory(quantity=42)
        response = self.client.get(f"{API_V1}/inventory/{inv.pk}/")
        self.assertEqual(response.data["id"], inv.pk)
        self.assertEqual(response.data["quantity"], 42)

    def test_retrieve_nonexistent_returns_404(self) -> None:
        response = self.client.get(f"{API_V1}/inventory/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_retrieve_unauthenticated_returns_401(self) -> None:
        inv = self._make_inventory()
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/inventory/{inv.pk}/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestInventoryViewSetCreate(APITestCase):
    """Тесты операции create для InventoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.product = cast(Product, ProductFactory(network_node=cls.node))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _inventory_data(self, **overrides: object) -> dict:
        data: dict = {
            "node": self.node.pk,
            "product": self.product.pk,
            "quantity": 20,
        }
        data.update(overrides)
        return data

    def test_create_returns_201(self) -> None:
        response = self.client.post(f"{API_V1}/inventory/", self._inventory_data())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_persists_to_db(self) -> None:
        self.client.post(f"{API_V1}/inventory/", self._inventory_data(quantity=99))
        self.assertTrue(Inventory.objects.filter(node=self.node, product=self.product, quantity=99).exists())

    def test_create_missing_node_returns_400(self) -> None:
        data = self._inventory_data()
        del data["node"]
        response = self.client.post(f"{API_V1}/inventory/", data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_missing_product_returns_400(self) -> None:
        data = self._inventory_data()
        del data["product"]
        response = self.client.post(f"{API_V1}/inventory/", data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.post(f"{API_V1}/inventory/", self._inventory_data())
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_create_duplicate_node_product_returns_400(self) -> None:
        Inventory.objects.create(node=self.node, product=self.product, quantity=5)
        response = self.client.post(f"{API_V1}/inventory/", self._inventory_data())
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class TestInventoryViewSetUpdate(APITestCase):
    """Тесты операций update и partial_update для InventoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = UserFactory(is_active=True)
        cls.node = FactoryNodeFactory()
        cls.product = ProductFactory(network_node=cls.node)
        cls.inv = Inventory.objects.create(node=cls.node, product=cls.product, quantity=10)

    def setUp(self) -> None:
        self.client.force_authenticate(user=cast(User, self.user))

    def test_full_update_returns_200(self) -> None:
        data = {
            "node": self.node.pk,
            "product": self.product.pk,
            "quantity": 50,
            "min_stock_level": 5,
        }
        response = self.client.put(f"{API_V1}/inventory/{self.inv.pk}/", data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["quantity"], 50)

    def test_partial_update_quantity_returns_200(self) -> None:
        response = self.client.patch(
            f"{API_V1}/inventory/{self.inv.pk}/",
            {"quantity": 75},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["quantity"], 75)

    def test_update_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.patch(f"{API_V1}/inventory/{self.inv.pk}/", {"quantity": 1})
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestInventoryPartialUpdateStockMovement(APITestCase):
    """Тесты логирования StockMovement при partial_update InventoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.product = cast(Product, ProductFactory(network_node=cls.node))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)
        self.inv = Inventory.objects.create(node=self.node, product=self.product, quantity=10)

    def test_quantity_increase_creates_adjustment_movement(self) -> None:
        before = StockMovement.objects.filter(inventory=self.inv).count()
        self.client.patch(f"{API_V1}/inventory/{self.inv.pk}/", {"quantity": 25})
        after = StockMovement.objects.filter(inventory=self.inv).count()
        self.assertEqual(after, before + 1)
        movement = StockMovement.objects.filter(inventory=self.inv).latest("id")
        self.assertEqual(movement.movement_type, StockMovement.MovementType.ADJUSTMENT)
        self.assertEqual(movement.quantity, 15)

    def test_quantity_decrease_creates_negative_delta_movement(self) -> None:
        self.client.patch(f"{API_V1}/inventory/{self.inv.pk}/", {"quantity": 3})
        movement = StockMovement.objects.filter(inventory=self.inv).latest("id")
        self.assertEqual(movement.movement_type, StockMovement.MovementType.ADJUSTMENT)
        self.assertEqual(movement.quantity, -7)

    def test_unchanged_quantity_does_not_create_movement(self) -> None:
        before = StockMovement.objects.filter(inventory=self.inv).count()
        self.client.patch(f"{API_V1}/inventory/{self.inv.pk}/", {"quantity": 10})
        after = StockMovement.objects.filter(inventory=self.inv).count()
        self.assertEqual(after, before)

    def test_min_stock_level_only_change_does_not_create_movement(self) -> None:
        before = StockMovement.objects.filter(inventory=self.inv).count()
        self.client.patch(f"{API_V1}/inventory/{self.inv.pk}/", {"min_stock_level": 20})
        after = StockMovement.objects.filter(inventory=self.inv).count()
        self.assertEqual(after, before)

    def test_custom_note_is_stored_in_movement(self) -> None:
        self.client.patch(
            f"{API_V1}/inventory/{self.inv.pk}/",
            {"quantity": 50, "note": "Инвентаризация склада"},
        )
        movement = StockMovement.objects.filter(inventory=self.inv).latest("id")
        self.assertEqual(movement.note, "Инвентаризация склада")

    def test_default_note_used_when_note_omitted(self) -> None:
        self.client.patch(f"{API_V1}/inventory/{self.inv.pk}/", {"quantity": 30})
        movement = StockMovement.objects.filter(inventory=self.inv).latest("id")
        self.assertIn("Корректировка", movement.note)


class TestInventoryViewSetDelete(APITestCase):
    """Тесты операции destroy для InventoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.product = cast(Product, ProductFactory(network_node=cls.node))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_inventory(self) -> Inventory:
        return Inventory.objects.create(node=self.node, product=self.product, quantity=10)

    def test_delete_returns_204(self) -> None:
        inv = self._make_inventory()
        response = self.client.delete(f"{API_V1}/inventory/{inv.pk}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_removes_from_db(self) -> None:
        inv = self._make_inventory()
        pk = inv.pk
        self.client.delete(f"{API_V1}/inventory/{pk}/")
        self.assertFalse(Inventory.objects.filter(pk=pk).exists())

    def test_delete_unauthenticated_returns_401(self) -> None:
        inv = self._make_inventory()
        self.client.force_authenticate(user=None)
        response = self.client.delete(f"{API_V1}/inventory/{inv.pk}/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_delete_nonexistent_returns_404(self) -> None:
        response = self.client.delete(f"{API_V1}/inventory/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# StockMovementViewSet (read-only)
# ---------------------------------------------------------------------------


class TestStockMovementViewSetList(APITestCase):
    """Тесты операции list для StockMovementViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        node = cast(NetworkNode, FactoryNodeFactory())
        product = cast(Product, ProductFactory(network_node=node))
        cls.inventory = Inventory.objects.create(node=node, product=product, quantity=10)

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_movement(self, movement_type: str = "IN", quantity: int = 5) -> StockMovement:
        return StockMovement.objects.create(
            inventory=self.inventory,
            movement_type=movement_type,
            quantity=quantity,
        )

    def test_list_returns_200(self) -> None:
        response = self.client.get(f"{API_V1}/stock-movements/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_returns_all_movements(self) -> None:
        self._make_movement("IN", 10)
        self._make_movement("OUT", 3)

        response = self.client.get(f"{API_V1}/stock-movements/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 2)

    def test_list_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/stock-movements/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_list_inactive_user_returns_403(self) -> None:
        inactive = cast(User, UserFactory(is_active=False))
        self.client.force_authenticate(user=inactive)
        response = self.client.get(f"{API_V1}/stock-movements/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_response_contains_expected_fields(self) -> None:
        self._make_movement()
        response = self.client.get(f"{API_V1}/stock-movements/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        movement = response.data[0]
        self.assertIn("id", movement)
        self.assertIn("inventory", movement)
        self.assertIn("movement_type", movement)
        self.assertIn("quantity", movement)
        self.assertIn("created_at", movement)


class TestStockMovementViewSetRetrieve(APITestCase):
    """Тесты операции retrieve для StockMovementViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        node = cast(NetworkNode, FactoryNodeFactory())
        product = cast(Product, ProductFactory(network_node=node))
        cls.inventory = Inventory.objects.create(node=node, product=product, quantity=10)

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_movement(self, quantity: int = 5) -> StockMovement:
        return StockMovement.objects.create(
            inventory=self.inventory,
            movement_type="IN",
            quantity=quantity,
        )

    def test_retrieve_returns_200(self) -> None:
        movement = self._make_movement()
        response = self.client.get(f"{API_V1}/stock-movements/{movement.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_retrieve_returns_correct_movement(self) -> None:
        movement = self._make_movement(quantity=7)
        response = self.client.get(f"{API_V1}/stock-movements/{movement.pk}/")
        self.assertEqual(response.data["id"], movement.pk)
        self.assertEqual(response.data["quantity"], 7)

    def test_retrieve_nonexistent_returns_404(self) -> None:
        response = self.client.get(f"{API_V1}/stock-movements/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_retrieve_unauthenticated_returns_401(self) -> None:
        movement = self._make_movement()
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/stock-movements/{movement.pk}/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestStockMovementViewSetReadOnly(APITestCase):
    """Тесты: StockMovementViewSet доступен только для чтения (нет create/update/delete)."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        node = cast(NetworkNode, FactoryNodeFactory())
        product = cast(Product, ProductFactory(network_node=node))
        cls.inventory = Inventory.objects.create(node=node, product=product, quantity=10)
        cls.movement = StockMovement.objects.create(
            inventory=cls.inventory,
            movement_type="IN",
            quantity=5,
        )

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_create_not_allowed_returns_405(self) -> None:
        data = {
            "inventory": self.inventory.pk,
            "movement_type": "IN",
            "quantity": 10,
        }
        response = self.client.post(f"{API_V1}/stock-movements/", data)
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_update_not_allowed_returns_405(self) -> None:
        response = self.client.put(
            f"{API_V1}/stock-movements/{self.movement.pk}/",
            {"quantity": 99},
        )
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_partial_update_not_allowed_returns_405(self) -> None:
        response = self.client.patch(
            f"{API_V1}/stock-movements/{self.movement.pk}/",
            {"quantity": 99},
        )
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_delete_not_allowed_returns_405(self) -> None:
        response = self.client.delete(f"{API_V1}/stock-movements/{self.movement.pk}/")
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)


# ---------------------------------------------------------------------------
# InventoryFilter
# ---------------------------------------------------------------------------


class TestInventoryFilter(APITestCase):
    """Тесты фильтрации для InventoryViewSet (InventoryFilter)."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node_a = cast(NetworkNode, FactoryNodeFactory())
        cls.node_b = cast(NetworkNode, FactoryNodeFactory())
        cls.product_a = cast(Product, ProductFactory(network_node=cls.node_a))
        cls.product_b = cast(Product, ProductFactory(network_node=cls.node_b))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_filter_by_node_returns_only_matching_inventory(self) -> None:
        inv_a = Inventory.objects.create(node=self.node_a, product=self.product_a, quantity=10)
        inv_b = Inventory.objects.create(node=self.node_b, product=self.product_b, quantity=5)

        response = self.client.get(f"{API_V1}/inventory/", {"node": self.node_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(inv_a.pk, ids)
        self.assertNotIn(inv_b.pk, ids)

    def test_filter_by_product_returns_only_matching_inventory(self) -> None:
        inv_a = Inventory.objects.create(node=self.node_a, product=self.product_a, quantity=10)
        inv_b = Inventory.objects.create(node=self.node_b, product=self.product_b, quantity=5)

        response = self.client.get(f"{API_V1}/inventory/", {"product": self.product_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(inv_a.pk, ids)
        self.assertNotIn(inv_b.pk, ids)

    def test_filter_low_stock_returns_only_below_minimum_inventory(self) -> None:
        low_inv = Inventory.objects.create(
            node=self.node_a, product=self.product_a, quantity=2, min_stock_level=10
        )
        product_ok = cast(Product, ProductFactory(network_node=self.node_b))
        ok_inv = Inventory.objects.create(
            node=self.node_b, product=product_ok, quantity=50, min_stock_level=5
        )

        response = self.client.get(f"{API_V1}/inventory/", {"low_stock": "true"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(low_inv.pk, ids)
        self.assertNotIn(ok_inv.pk, ids)

    def test_filter_low_stock_false_returns_all_inventory(self) -> None:
        low_inv = Inventory.objects.create(
            node=self.node_a, product=self.product_a, quantity=1, min_stock_level=10
        )
        product_ok = cast(Product, ProductFactory(network_node=self.node_b))
        ok_inv = Inventory.objects.create(
            node=self.node_b, product=product_ok, quantity=100, min_stock_level=5
        )

        response = self.client.get(f"{API_V1}/inventory/", {"low_stock": "false"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(low_inv.pk, ids)
        self.assertIn(ok_inv.pk, ids)
