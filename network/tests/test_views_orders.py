"""
Тесты ViewSet'ов для заказов и заявок на возврат (network.views.orders).

Покрывают: list, retrieve, create, update, partial_update, delete,
фильтрацию (OrderFilter, ReturnRequestFilter)
и проверки прав доступа (неаутентифицированный → 401).

Используют APITestCase для совместимости с python manage.py test и pytest.

Оптимизация: дорогостоящие объекты (UserFactory, FactoryNodeFactory)
создаются в setUpTestData() один раз на весь класс, а не на каждый тест.
"""

from __future__ import annotations

from typing import cast

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import NetworkNode, Order, Product, ReturnRequest
from network.tests.factories import FactoryNodeFactory, ProductFactory, UserFactory

API_V1 = "/api/v1"


# ---------------------------------------------------------------------------
# OrderViewSet
# ---------------------------------------------------------------------------


class TestOrderViewSetList(APITestCase):
    """Тесты операции list для OrderViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_order(self, **kwargs: object) -> Order:
        return Order.objects.create(
            seller_node=self.node,
            status=Order.Status.PENDING,
            total_amount="1000.00",
            **kwargs,
        )

    def test_list_returns_200(self) -> None:
        response = self.client.get(f"{API_V1}/orders/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_returns_all_orders(self) -> None:
        self._make_order()
        self._make_order()

        response = self.client.get(f"{API_V1}/orders/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 2)

    def test_list_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/orders/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_list_inactive_user_returns_403(self) -> None:
        inactive = cast(User, UserFactory(is_active=False))
        self.client.force_authenticate(user=inactive)
        response = self.client.get(f"{API_V1}/orders/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_response_contains_expected_fields(self) -> None:
        self._make_order()
        response = self.client.get(f"{API_V1}/orders/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        order = response.data[0]
        self.assertIn("id", order)
        self.assertIn("status", order)
        self.assertIn("total_amount", order)
        self.assertIn("seller_node", order)


class TestOrderViewSetRetrieve(APITestCase):
    """Тесты операции retrieve для OrderViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_order(self) -> Order:
        return Order.objects.create(
            seller_node=self.node,
            status=Order.Status.PENDING,
            total_amount="1000.00",
        )

    def test_retrieve_returns_200(self) -> None:
        order = self._make_order()
        response = self.client.get(f"{API_V1}/orders/{order.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_retrieve_returns_correct_order(self) -> None:
        order = self._make_order()
        response = self.client.get(f"{API_V1}/orders/{order.pk}/")
        self.assertEqual(response.data["id"], order.pk)

    def test_retrieve_nonexistent_returns_404(self) -> None:
        response = self.client.get(f"{API_V1}/orders/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_retrieve_unauthenticated_returns_401(self) -> None:
        order = self._make_order()
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/orders/{order.pk}/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestOrderViewSetCreate(APITestCase):
    """Тесты операции create для OrderViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _order_data(self, **overrides: object) -> dict:
        data: dict = {
            "seller_node": self.node.pk,
            "status": "PENDING",
            "total_amount": "500.00",
            "currency": "RUB",
        }
        data.update(overrides)
        return data

    def test_create_returns_201(self) -> None:
        response = self.client.post(f"{API_V1}/orders/", self._order_data())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_persists_to_db(self) -> None:
        self.client.post(f"{API_V1}/orders/", self._order_data(total_amount="750.00"))
        self.assertTrue(Order.objects.filter(total_amount="750.00").exists())

    def test_create_with_buyer(self) -> None:
        buyer = cast(User, UserFactory())
        data = self._order_data(buyer=buyer.pk)
        response = self.client.post(f"{API_V1}/orders/", data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_missing_seller_node_returns_400(self) -> None:
        data = self._order_data()
        del data["seller_node"]
        response = self.client.post(f"{API_V1}/orders/", data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.post(f"{API_V1}/orders/", self._order_data())
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestOrderViewSetUpdate(APITestCase):
    """Тесты операций update и partial_update для OrderViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.order = Order.objects.create(
            seller_node=cls.node,
            status=Order.Status.PENDING,
            total_amount="1000.00",
        )

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_full_update_returns_200(self) -> None:
        data = {
            "seller_node": self.node.pk,
            "status": "CONFIRMED",
            "total_amount": "1500.00",
            "currency": "RUB",
        }
        response = self.client.put(f"{API_V1}/orders/{self.order.pk}/", data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CONFIRMED")

    def test_partial_update_status_returns_200(self) -> None:
        response = self.client.patch(
            f"{API_V1}/orders/{self.order.pk}/",
            {"status": "SHIPPED"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "SHIPPED")

    def test_update_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.patch(f"{API_V1}/orders/{self.order.pk}/", {"status": "CANCELLED"})
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestOrderViewSetDelete(APITestCase):
    """Тесты операции destroy для OrderViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_order(self) -> Order:
        return Order.objects.create(
            seller_node=self.node,
            status=Order.Status.PENDING,
            total_amount="1000.00",
        )

    def test_delete_returns_204(self) -> None:
        order = self._make_order()
        response = self.client.delete(f"{API_V1}/orders/{order.pk}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_removes_from_db(self) -> None:
        order = self._make_order()
        pk = order.pk
        self.client.delete(f"{API_V1}/orders/{pk}/")
        self.assertFalse(Order.objects.filter(pk=pk).exists())

    def test_delete_unauthenticated_returns_401(self) -> None:
        order = self._make_order()
        self.client.force_authenticate(user=None)
        response = self.client.delete(f"{API_V1}/orders/{order.pk}/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_delete_nonexistent_returns_404(self) -> None:
        response = self.client.delete(f"{API_V1}/orders/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# ReturnRequestViewSet
# ---------------------------------------------------------------------------


class TestReturnRequestViewSetList(APITestCase):
    """Тесты операции list для ReturnRequestViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.product = cast(Product, ProductFactory(network_node=cls.node))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_rr(self) -> ReturnRequest:
        return ReturnRequest.objects.create(
            product=self.product,
            node=self.node,
            reason=ReturnRequest.Reason.DEFECT,
            description="Заводской дефект",
        )

    def test_list_returns_200(self) -> None:
        response = self.client.get(f"{API_V1}/return-requests/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_returns_all_return_requests(self) -> None:
        self._make_rr()
        self._make_rr()

        response = self.client.get(f"{API_V1}/return-requests/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 2)

    def test_list_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/return-requests/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_list_inactive_user_returns_403(self) -> None:
        inactive = cast(User, UserFactory(is_active=False))
        self.client.force_authenticate(user=inactive)
        response = self.client.get(f"{API_V1}/return-requests/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_response_contains_expected_fields(self) -> None:
        self._make_rr()
        response = self.client.get(f"{API_V1}/return-requests/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        rr = response.data[0]
        self.assertIn("id", rr)
        self.assertIn("reason", rr)
        self.assertIn("status", rr)
        self.assertIn("product", rr)


class TestReturnRequestViewSetRetrieve(APITestCase):
    """Тесты операции retrieve для ReturnRequestViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.product = cast(Product, ProductFactory(network_node=cls.node))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_rr(self) -> ReturnRequest:
        return ReturnRequest.objects.create(
            product=self.product,
            node=self.node,
            reason=ReturnRequest.Reason.DEFECT,
            description="Заводской дефект",
        )

    def test_retrieve_returns_200(self) -> None:
        rr = self._make_rr()
        response = self.client.get(f"{API_V1}/return-requests/{rr.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_retrieve_returns_correct_return_request(self) -> None:
        rr = self._make_rr()
        response = self.client.get(f"{API_V1}/return-requests/{rr.pk}/")
        self.assertEqual(response.data["id"], rr.pk)

    def test_retrieve_nonexistent_returns_404(self) -> None:
        response = self.client.get(f"{API_V1}/return-requests/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_retrieve_unauthenticated_returns_401(self) -> None:
        rr = self._make_rr()
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/return-requests/{rr.pk}/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestReturnRequestViewSetCreate(APITestCase):
    """Тесты операции create для ReturnRequestViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.product = cast(Product, ProductFactory(network_node=cls.node))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _rr_data(self, **overrides: object) -> dict:
        data: dict = {
            "product": self.product.pk,
            "node": self.node.pk,
            "reason": "DEFECT",
            "description": "Описание дефекта",
        }
        data.update(overrides)
        return data

    def test_create_returns_201(self) -> None:
        response = self.client.post(f"{API_V1}/return-requests/", self._rr_data())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_persists_to_db(self) -> None:
        self.client.post(f"{API_V1}/return-requests/", self._rr_data())
        self.assertTrue(
            ReturnRequest.objects.filter(
                product=self.product,
                reason=ReturnRequest.Reason.DEFECT,
            ).exists()
        )

    def test_create_with_buyer(self) -> None:
        buyer = cast(User, UserFactory())
        data = self._rr_data(buyer=buyer.pk)
        response = self.client.post(f"{API_V1}/return-requests/", data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_missing_product_returns_400(self) -> None:
        data = self._rr_data()
        del data["product"]
        response = self.client.post(f"{API_V1}/return-requests/", data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_missing_reason_returns_400(self) -> None:
        data = self._rr_data()
        del data["reason"]
        response = self.client.post(f"{API_V1}/return-requests/", data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.post(f"{API_V1}/return-requests/", self._rr_data())
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestReturnRequestViewSetUpdate(APITestCase):
    """Тесты операций update и partial_update для ReturnRequestViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.product = cast(Product, ProductFactory(network_node=cls.node))
        cls.rr = ReturnRequest.objects.create(
            product=cls.product,
            node=cls.node,
            reason=ReturnRequest.Reason.DEFECT,
            description="Дефект",
        )

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_full_update_returns_200(self) -> None:
        data = {
            "product": self.product.pk,
            "node": self.node.pk,
            "reason": "WARRANTY",
            "status": "APPROVED",
            "description": "Гарантийный случай",
        }
        response = self.client.put(f"{API_V1}/return-requests/{self.rr.pk}/", data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["reason"], "WARRANTY")

    def test_partial_update_status_returns_200(self) -> None:
        response = self.client.patch(
            f"{API_V1}/return-requests/{self.rr.pk}/",
            {"status": "APPROVED"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "APPROVED")

    def test_update_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.patch(f"{API_V1}/return-requests/{self.rr.pk}/", {"status": "REJECTED"})
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestReturnRequestViewSetDelete(APITestCase):
    """Тесты операции destroy для ReturnRequestViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.product = cast(Product, ProductFactory(network_node=cls.node))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_rr(self) -> ReturnRequest:
        return ReturnRequest.objects.create(
            product=self.product,
            node=self.node,
            reason=ReturnRequest.Reason.DEFECT,
            description="Дефект",
        )

    def test_delete_returns_204(self) -> None:
        rr = self._make_rr()
        response = self.client.delete(f"{API_V1}/return-requests/{rr.pk}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_removes_from_db(self) -> None:
        rr = self._make_rr()
        pk = rr.pk
        self.client.delete(f"{API_V1}/return-requests/{pk}/")
        self.assertFalse(ReturnRequest.objects.filter(pk=pk).exists())

    def test_delete_unauthenticated_returns_401(self) -> None:
        rr = self._make_rr()
        self.client.force_authenticate(user=None)
        response = self.client.delete(f"{API_V1}/return-requests/{rr.pk}/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_delete_nonexistent_returns_404(self) -> None:
        response = self.client.delete(f"{API_V1}/return-requests/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# OrderFilter
# ---------------------------------------------------------------------------


class TestOrderFilter(APITestCase):
    """Тесты фильтрации для OrderViewSet (OrderFilter)."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node_a = cast(NetworkNode, FactoryNodeFactory())
        cls.node_b = cast(NetworkNode, FactoryNodeFactory())

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_order(self, node, status_val: str = "PENDING") -> Order:
        return Order.objects.create(
            seller_node=node,
            status=status_val,
            total_amount="1000.00",
        )

    def test_filter_by_status_returns_only_matching_orders(self) -> None:
        pending_order = self._make_order(self.node_a, "PENDING")
        confirmed_order = self._make_order(self.node_a, "CONFIRMED")

        response = self.client.get(f"{API_V1}/orders/", {"status": "PENDING"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(pending_order.pk, ids)
        self.assertNotIn(confirmed_order.pk, ids)

    def test_filter_by_seller_node_returns_only_matching_orders(self) -> None:
        order_a = self._make_order(self.node_a)
        order_b = self._make_order(self.node_b)

        response = self.client.get(f"{API_V1}/orders/", {"seller_node": self.node_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(order_a.pk, ids)
        self.assertNotIn(order_b.pk, ids)

    def test_filter_by_buyer_returns_only_matching_orders(self) -> None:
        buyer = cast(User, UserFactory(is_active=True))
        order_with_buyer = Order.objects.create(
            seller_node=self.node_a, status="PENDING", total_amount="500.00", buyer=buyer
        )
        order_no_buyer = Order.objects.create(
            seller_node=self.node_a, status="PENDING", total_amount="500.00"
        )

        response = self.client.get(f"{API_V1}/orders/", {"buyer": buyer.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(order_with_buyer.pk, ids)
        self.assertNotIn(order_no_buyer.pk, ids)

    def test_filter_by_created_after_excludes_older_orders(self) -> None:
        order = self._make_order(self.node_a)

        response_future = self.client.get(f"{API_V1}/orders/", {"created_after": "2099-01-01"})
        self.assertEqual(response_future.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response_future.data]
        self.assertNotIn(order.pk, ids)

        response_past = self.client.get(f"{API_V1}/orders/", {"created_after": "2000-01-01"})
        self.assertEqual(response_past.status_code, status.HTTP_200_OK)
        ids_past = [item["id"] for item in response_past.data]
        self.assertIn(order.pk, ids_past)

    def test_filter_by_created_before_excludes_newer_orders(self) -> None:
        order = self._make_order(self.node_a)

        response_past = self.client.get(f"{API_V1}/orders/", {"created_before": "2000-01-01"})
        self.assertEqual(response_past.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response_past.data]
        self.assertNotIn(order.pk, ids)

        response_future = self.client.get(f"{API_V1}/orders/", {"created_before": "2099-01-01"})
        self.assertEqual(response_future.status_code, status.HTTP_200_OK)
        ids_future = [item["id"] for item in response_future.data]
        self.assertIn(order.pk, ids_future)

    def test_filter_by_date_range_returns_only_orders_in_range(self) -> None:
        order = self._make_order(self.node_a)

        response = self.client.get(
            f"{API_V1}/orders/",
            {"created_after": "2000-01-01", "created_before": "2099-12-31"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(order.pk, ids)

        response_narrow = self.client.get(
            f"{API_V1}/orders/",
            {"created_after": "2099-01-01", "created_before": "2099-12-31"},
        )
        self.assertEqual(response_narrow.status_code, status.HTTP_200_OK)
        ids_narrow = [item["id"] for item in response_narrow.data]
        self.assertNotIn(order.pk, ids_narrow)


# ---------------------------------------------------------------------------
# ReturnRequestFilter
# ---------------------------------------------------------------------------


class TestReturnRequestFilter(APITestCase):
    """Тесты фильтрации для ReturnRequestViewSet (ReturnRequestFilter)."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node_a = cast(NetworkNode, FactoryNodeFactory())
        cls.node_b = cast(NetworkNode, FactoryNodeFactory())
        cls.product_a = cast(Product, ProductFactory(network_node=cls.node_a))
        cls.product_b = cast(Product, ProductFactory(network_node=cls.node_b))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _make_rr(self, node, product, reason: str = "DEFECT", rr_status: str = "PENDING") -> ReturnRequest:
        return ReturnRequest.objects.create(
            product=product,
            node=node,
            reason=reason,
            status=rr_status,
            description="Тест",
        )

    def test_filter_by_status_returns_only_matching_return_requests(self) -> None:
        rr_pending = self._make_rr(self.node_a, self.product_a, rr_status="PENDING")
        rr_approved = self._make_rr(self.node_a, self.product_a, rr_status="APPROVED")

        response = self.client.get(f"{API_V1}/return-requests/", {"status": "APPROVED"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(rr_approved.pk, ids)
        self.assertNotIn(rr_pending.pk, ids)

    def test_filter_by_reason_returns_only_matching_return_requests(self) -> None:
        rr_defect = self._make_rr(self.node_a, self.product_a, reason="DEFECT")
        rr_warranty = self._make_rr(self.node_a, self.product_a, reason="WARRANTY")

        response = self.client.get(f"{API_V1}/return-requests/", {"reason": "DEFECT"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(rr_defect.pk, ids)
        self.assertNotIn(rr_warranty.pk, ids)

    def test_filter_by_node_returns_only_matching_return_requests(self) -> None:
        rr_a = self._make_rr(self.node_a, self.product_a)
        rr_b = self._make_rr(self.node_b, self.product_b)

        response = self.client.get(f"{API_V1}/return-requests/", {"node": self.node_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(rr_a.pk, ids)
        self.assertNotIn(rr_b.pk, ids)

    def test_filter_by_product_returns_only_matching_return_requests(self) -> None:
        rr_a = self._make_rr(self.node_a, self.product_a)
        rr_b = self._make_rr(self.node_b, self.product_b)

        response = self.client.get(f"{API_V1}/return-requests/", {"product": self.product_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(rr_a.pk, ids)
        self.assertNotIn(rr_b.pk, ids)
