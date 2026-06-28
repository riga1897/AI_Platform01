"""
Тесты идемпотентности REST API.

Проверяют соответствие HTTP-семантике:
- PUT: повторный запрос с теми же данными возвращает 200 и оставляет состояние
  ресурса неизменным.
- PATCH: повторный запрос с теми же данными не меняет результат.
- DELETE: первый запрос возвращает 204, повторный — 404.

Требование: docs/requirements.md § «Тесты на идемпотентность — для PUT, DELETE, PATCH».
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.test import APITestCase

from network.models import Order, ReturnRequest
from network.tests.factories import (
    FactoryNodeFactory,
    ProductFactory,
    RetailNetworkFactory,
    UserFactory,
)

API_V1 = "/api/v1"


class TestNetworkNodePutIdempotency(APITestCase):
    """PUT /api/v1/network-nodes/{id}/ — идемпотентность."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()

    def _put_payload(self, **overrides: object) -> dict:
        data: dict = {
            "name": "Завод Идемпотент",
            "node_type": "FACTORY",
            "email": "idempotent@factory.com",
            "country": "Россия",
            "city": "Казань",
            "street": "Победы",
            "house_number": "1",
        }
        data.update(overrides)
        return data

    def test_put_twice_returns_200_both_times(self) -> None:
        """Повторный PUT с теми же данными возвращает 200 оба раза."""
        url = f"{API_V1}/network-nodes/{self.node.pk}/"
        payload = self._put_payload()

        r1 = self.client.put(url, payload)
        r2 = self.client.put(url, payload)

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)

    def test_put_twice_leaves_same_state(self) -> None:
        """После двух идентичных PUT ресурс находится в одном и том же состоянии."""
        url = f"{API_V1}/network-nodes/{self.node.pk}/"
        payload = self._put_payload()

        r1 = self.client.put(url, payload)
        r2 = self.client.put(url, payload)

        self.assertEqual(r1.data["name"], r2.data["name"])
        self.assertEqual(r1.data["email"], r2.data["email"])
        self.assertEqual(r1.data["city"], r2.data["city"])

    def test_put_with_different_data_updates_resource(self) -> None:
        """PUT с разными данными меняет состояние ресурса."""
        url = f"{API_V1}/network-nodes/{self.node.pk}/"

        self.client.put(url, self._put_payload(name="Первое имя"))
        r2 = self.client.put(url, self._put_payload(name="Второе имя"))

        self.assertEqual(r2.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.data["name"], "Второе имя")

    def test_put_debt_field_is_ignored(self) -> None:
        """PUT игнорирует попытку изменить поле debt (read-only)."""
        url = f"{API_V1}/network-nodes/{self.node.pk}/"
        r = self.client.put(url, self._put_payload(debt="99999.99"))
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["debt"], "0.00")


class TestNetworkNodePatchIdempotency(APITestCase):
    """PATCH /api/v1/network-nodes/{id}/ — идемпотентность."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()

    def test_patch_twice_returns_200_both_times(self) -> None:
        """Повторный PATCH с теми же данными возвращает 200 оба раза."""
        url = f"{API_V1}/network-nodes/{self.node.pk}/"
        patch = {"city": "Новосибирск"}

        r1 = self.client.patch(url, patch)
        r2 = self.client.patch(url, patch)

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)

    def test_patch_twice_leaves_same_state(self) -> None:
        """После двух идентичных PATCH состояние ресурса не меняется."""
        url = f"{API_V1}/network-nodes/{self.node.pk}/"
        patch = {"city": "Новосибирск"}

        r1 = self.client.patch(url, patch)
        r2 = self.client.patch(url, patch)

        self.assertEqual(r1.data["city"], r2.data["city"])
        self.assertEqual(r1.data["city"], "Новосибирск")

    def test_patch_only_changes_specified_fields(self) -> None:
        """PATCH меняет только переданные поля, остальные остаются неизменными."""
        original_name = self.node.name  # type: ignore[attr-defined]
        url = f"{API_V1}/network-nodes/{self.node.pk}/"

        r = self.client.patch(url, {"city": "Сочи"})

        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["city"], "Сочи")
        self.assertEqual(r.data["name"], original_name)

    def test_patch_nonexistent_returns_404(self) -> None:
        """PATCH несуществующего ресурса → 404."""
        r = self.client.patch(f"{API_V1}/network-nodes/99999/", {"city": "Омск"})
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)


class TestNetworkNodeDeleteIdempotency(APITestCase):
    """DELETE /api/v1/network-nodes/{id}/ — семантика повторного удаления."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_delete_returns_204(self) -> None:
        """Первый DELETE возвращает 204 No Content."""
        node = FactoryNodeFactory()
        r = self.client.delete(f"{API_V1}/network-nodes/{node.pk}/")
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_twice_second_returns_404(self) -> None:
        """Повторный DELETE удалённого ресурса возвращает 404 Not Found."""
        node = FactoryNodeFactory()
        url = f"{API_V1}/network-nodes/{node.pk}/"

        r1 = self.client.delete(url)
        r2 = self.client.delete(url)

        self.assertEqual(r1.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(r2.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_makes_resource_unreachable(self) -> None:
        """После DELETE ресурс недоступен через GET."""
        node = FactoryNodeFactory()
        url = f"{API_V1}/network-nodes/{node.pk}/"

        self.client.delete(url)
        r = self.client.get(url)

        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_nonexistent_returns_404(self) -> None:
        """DELETE несуществующего ресурса → 404."""
        r = self.client.delete(f"{API_V1}/network-nodes/99999/")
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_unauthenticated_returns_401(self) -> None:
        """Анонимный DELETE → 401 / 403."""
        node = FactoryNodeFactory()
        self.client.force_authenticate(user=None)
        r = self.client.delete(f"{API_V1}/network-nodes/{node.pk}/")
        self.assertIn(
            r.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestRetailNetworkPutIdempotency(APITestCase):
    """PUT /api/v1/network-nodes/{id}/ — идемпотентность для RetailNetwork узла."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.supplier = FactoryNodeFactory()
        self.node = RetailNetworkFactory(supplier=self.supplier)

    def _put_payload(self, **overrides: object) -> dict:
        data: dict = {
            "name": "Розничная сеть Идемпотент",
            "node_type": "RETAIL_NETWORK",
            "email": "retail.idem@example.com",
            "country": "Россия",
            "city": "Ростов-на-Дону",
            "street": "Пушкинская",
            "house_number": "10",
            "supplier": self.supplier.pk,  # type: ignore[attr-defined]
        }
        data.update(overrides)
        return data

    def test_put_retail_node_twice_leaves_same_hierarchy_level(self) -> None:
        """Повторный PUT не меняет hierarchy_level узла."""
        url = f"{API_V1}/network-nodes/{self.node.pk}/"
        payload = self._put_payload()

        r1 = self.client.put(url, payload)
        r2 = self.client.put(url, payload)

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)
        self.assertEqual(r1.data["hierarchy_level"], r2.data["hierarchy_level"])


# ---------------------------------------------------------------------------
# Product
# ---------------------------------------------------------------------------


class TestProductPutIdempotency(APITestCase):
    """PUT /api/v1/products/{id}/ — идемпотентность."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()
        self.product = ProductFactory(network_node=self.node)

    def _put_payload(self, **overrides: object) -> dict:
        data: dict = {
            "name": "Товар Идемпотент",
            "model": "MODEL-IDEM",
            "release_date": "2024-01-15",
            "network_node": self.node.pk,
            "price": "999.00",
            "currency": "RUB",
            "stock": 10,
        }
        data.update(overrides)
        return data

    def test_put_twice_returns_200_both_times(self) -> None:
        """Повторный PUT с теми же данными возвращает 200 оба раза."""
        url = f"{API_V1}/products/{self.product.pk}/"
        payload = self._put_payload()

        r1 = self.client.put(url, payload)
        r2 = self.client.put(url, payload)

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)

    def test_put_twice_leaves_same_state(self) -> None:
        """После двух идентичных PUT состояние ресурса не меняется."""
        url = f"{API_V1}/products/{self.product.pk}/"
        payload = self._put_payload()

        r1 = self.client.put(url, payload)
        r2 = self.client.put(url, payload)

        self.assertEqual(r1.data["name"], r2.data["name"])
        self.assertEqual(r1.data["price"], r2.data["price"])

    def test_put_with_different_name_updates_resource(self) -> None:
        """PUT с другим именем меняет состояние ресурса."""
        url = f"{API_V1}/products/{self.product.pk}/"

        self.client.put(url, self._put_payload(name="Имя 1"))
        r2 = self.client.put(url, self._put_payload(name="Имя 2"))

        self.assertEqual(r2.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.data["name"], "Имя 2")


class TestProductPatchIdempotency(APITestCase):
    """PATCH /api/v1/products/{id}/ — идемпотентность."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()
        self.product = ProductFactory(network_node=self.node)

    def test_patch_twice_returns_200_both_times(self) -> None:
        """Повторный PATCH с теми же данными возвращает 200 оба раза."""
        url = f"{API_V1}/products/{self.product.pk}/"
        patch = {"price": "1234.00"}

        r1 = self.client.patch(url, patch)
        r2 = self.client.patch(url, patch)

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)

    def test_patch_twice_leaves_same_state(self) -> None:
        """После двух идентичных PATCH состояние ресурса не меняется."""
        url = f"{API_V1}/products/{self.product.pk}/"
        patch = {"stock": 42}

        r1 = self.client.patch(url, patch)
        r2 = self.client.patch(url, patch)

        self.assertEqual(r1.data["stock"], r2.data["stock"])
        self.assertEqual(r1.data["stock"], 42)

    def test_patch_only_changes_specified_fields(self) -> None:
        """PATCH меняет только переданные поля, прочие остаются неизменными."""
        original_name = self.product.name
        url = f"{API_V1}/products/{self.product.pk}/"

        r = self.client.patch(url, {"price": "777.00"})

        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["price"], "777.00")
        self.assertEqual(r.data["name"], original_name)

    def test_patch_nonexistent_returns_404(self) -> None:
        """PATCH несуществующего товара → 404."""
        r = self.client.patch(f"{API_V1}/products/99999/", {"price": "1.00"})
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)


class TestProductDeleteIdempotency(APITestCase):
    """DELETE /api/v1/products/{id}/ — семантика повторного удаления."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()

    def test_delete_returns_204(self) -> None:
        """Первый DELETE возвращает 204 No Content."""
        product = ProductFactory(network_node=self.node)
        r = self.client.delete(f"{API_V1}/products/{product.pk}/")
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_twice_second_returns_404(self) -> None:
        """Повторный DELETE удалённого товара возвращает 404 Not Found."""
        product = ProductFactory(network_node=self.node)
        url = f"{API_V1}/products/{product.pk}/"

        r1 = self.client.delete(url)
        r2 = self.client.delete(url)

        self.assertEqual(r1.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(r2.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_makes_resource_unreachable(self) -> None:
        """После DELETE товар недоступен через GET."""
        product = ProductFactory(network_node=self.node)
        url = f"{API_V1}/products/{product.pk}/"

        self.client.delete(url)
        r = self.client.get(url)

        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# Order
# ---------------------------------------------------------------------------


class TestOrderPutIdempotency(APITestCase):
    """PUT /api/v1/orders/{id}/ — идемпотентность."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()
        self.order = Order.objects.create(
            seller_node=self.node,
            status=Order.Status.PENDING,
            total_amount="500.00",
        )

    def _put_payload(self, **overrides: object) -> dict:
        data: dict = {
            "seller_node": self.node.pk,
            "status": "PENDING",
            "total_amount": "500.00",
            "currency": "RUB",
            "note": "идемпотентный тест",
        }
        data.update(overrides)
        return data

    def test_put_twice_returns_200_both_times(self) -> None:
        """Повторный PUT с теми же данными возвращает 200 оба раза."""
        url = f"{API_V1}/orders/{self.order.pk}/"
        payload = self._put_payload()

        r1 = self.client.put(url, payload)
        r2 = self.client.put(url, payload)

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)

    def test_put_twice_leaves_same_state(self) -> None:
        """После двух идентичных PUT заказ остаётся в том же состоянии."""
        url = f"{API_V1}/orders/{self.order.pk}/"
        payload = self._put_payload()

        r1 = self.client.put(url, payload)
        r2 = self.client.put(url, payload)

        self.assertEqual(r1.data["status"], r2.data["status"])
        self.assertEqual(r1.data["total_amount"], r2.data["total_amount"])

    def test_put_updates_status(self) -> None:
        """PUT с другим статусом меняет состояние ресурса."""
        url = f"{API_V1}/orders/{self.order.pk}/"

        self.client.put(url, self._put_payload(status="PENDING"))
        r2 = self.client.put(url, self._put_payload(status="CONFIRMED"))

        self.assertEqual(r2.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.data["status"], "CONFIRMED")


class TestOrderPatchIdempotency(APITestCase):
    """PATCH /api/v1/orders/{id}/ — идемпотентность."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()
        self.order = Order.objects.create(
            seller_node=self.node,
            status=Order.Status.PENDING,
            total_amount="500.00",
        )

    def test_patch_twice_returns_200_both_times(self) -> None:
        """Повторный PATCH с теми же данными возвращает 200 оба раза."""
        url = f"{API_V1}/orders/{self.order.pk}/"
        patch = {"note": "примечание-идемпотент"}

        r1 = self.client.patch(url, patch)
        r2 = self.client.patch(url, patch)

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)

    def test_patch_twice_leaves_same_state(self) -> None:
        """После двух идентичных PATCH состояние заказа не меняется."""
        url = f"{API_V1}/orders/{self.order.pk}/"
        patch = {"status": "CONFIRMED"}

        r1 = self.client.patch(url, patch)
        r2 = self.client.patch(url, patch)

        self.assertEqual(r1.data["status"], r2.data["status"])
        self.assertEqual(r1.data["status"], "CONFIRMED")

    def test_patch_only_changes_specified_fields(self) -> None:
        """PATCH меняет только переданные поля, прочие остаются неизменными."""
        url = f"{API_V1}/orders/{self.order.pk}/"

        r = self.client.patch(url, {"note": "только примечание"})

        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["note"], "только примечание")
        self.assertEqual(r.data["status"], "PENDING")


class TestOrderDeleteIdempotency(APITestCase):
    """DELETE /api/v1/orders/{id}/ — семантика повторного удаления."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()

    def test_delete_returns_204(self) -> None:
        """Первый DELETE возвращает 204 No Content."""
        order = Order.objects.create(seller_node=self.node, total_amount="100.00")
        r = self.client.delete(f"{API_V1}/orders/{order.pk}/")
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_twice_second_returns_404(self) -> None:
        """Повторный DELETE удалённого заказа возвращает 404 Not Found."""
        order = Order.objects.create(seller_node=self.node, total_amount="100.00")
        url = f"{API_V1}/orders/{order.pk}/"

        r1 = self.client.delete(url)
        r2 = self.client.delete(url)

        self.assertEqual(r1.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(r2.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_makes_resource_unreachable(self) -> None:
        """После DELETE заказ недоступен через GET."""
        order = Order.objects.create(seller_node=self.node, total_amount="100.00")
        url = f"{API_V1}/orders/{order.pk}/"

        self.client.delete(url)
        r = self.client.get(url)

        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# ReturnRequest
# ---------------------------------------------------------------------------


class TestReturnRequestPutIdempotency(APITestCase):
    """PUT /api/v1/return-requests/{id}/ — идемпотентность."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()
        self.product = ProductFactory(network_node=self.node)
        self.return_request = ReturnRequest.objects.create(
            product=self.product,
            node=self.node,
            reason=ReturnRequest.Reason.DEFECT,
            status=ReturnRequest.Status.PENDING,
        )

    def _put_payload(self, **overrides: object) -> dict:
        data: dict = {
            "product": self.product.pk,
            "node": self.node.pk,
            "reason": "DEFECT",
            "status": "PENDING",
            "description": "Тест идемпотентности",
            "resolution_note": "",
        }
        data.update(overrides)
        return data

    def test_put_twice_returns_200_both_times(self) -> None:
        """Повторный PUT с теми же данными возвращает 200 оба раза."""
        url = f"{API_V1}/return-requests/{self.return_request.pk}/"
        payload = self._put_payload()

        r1 = self.client.put(url, payload)
        r2 = self.client.put(url, payload)

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)

    def test_put_twice_leaves_same_state(self) -> None:
        """После двух идентичных PUT заявка остаётся в том же состоянии."""
        url = f"{API_V1}/return-requests/{self.return_request.pk}/"
        payload = self._put_payload()

        r1 = self.client.put(url, payload)
        r2 = self.client.put(url, payload)

        self.assertEqual(r1.data["reason"], r2.data["reason"])
        self.assertEqual(r1.data["status"], r2.data["status"])

    def test_put_updates_status(self) -> None:
        """PUT с другим статусом меняет состояние ресурса."""
        url = f"{API_V1}/return-requests/{self.return_request.pk}/"

        self.client.put(url, self._put_payload(status="PENDING"))
        r2 = self.client.put(url, self._put_payload(status="APPROVED", resolution_note="Одобрено"))

        self.assertEqual(r2.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.data["status"], "APPROVED")


class TestReturnRequestPatchIdempotency(APITestCase):
    """PATCH /api/v1/return-requests/{id}/ — идемпотентность."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()
        self.product = ProductFactory(network_node=self.node)
        self.return_request = ReturnRequest.objects.create(
            product=self.product,
            node=self.node,
            reason=ReturnRequest.Reason.DEFECT,
            status=ReturnRequest.Status.PENDING,
        )

    def test_patch_twice_returns_200_both_times(self) -> None:
        """Повторный PATCH с теми же данными возвращает 200 оба раза."""
        url = f"{API_V1}/return-requests/{self.return_request.pk}/"
        patch = {"description": "описание-идемпотент"}

        r1 = self.client.patch(url, patch)
        r2 = self.client.patch(url, patch)

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)

    def test_patch_twice_leaves_same_state(self) -> None:
        """После двух идентичных PATCH состояние заявки не меняется."""
        url = f"{API_V1}/return-requests/{self.return_request.pk}/"
        patch = {"status": "APPROVED", "resolution_note": "Дубль одобрения"}

        r1 = self.client.patch(url, patch)
        r2 = self.client.patch(url, patch)

        self.assertEqual(r1.data["status"], r2.data["status"])
        self.assertEqual(r1.data["resolution_note"], r2.data["resolution_note"])

    def test_patch_only_changes_specified_fields(self) -> None:
        """PATCH меняет только переданные поля, прочие остаются неизменными."""
        url = f"{API_V1}/return-requests/{self.return_request.pk}/"

        r = self.client.patch(url, {"resolution_note": "только заметка"})

        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["resolution_note"], "только заметка")
        self.assertEqual(r.data["reason"], "DEFECT")


class TestReturnRequestDeleteIdempotency(APITestCase):
    """DELETE /api/v1/return-requests/{id}/ — семантика повторного удаления."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.node = FactoryNodeFactory()
        self.product = ProductFactory(network_node=self.node)

    def test_delete_returns_204(self) -> None:
        """Первый DELETE возвращает 204 No Content."""
        rr = ReturnRequest.objects.create(
            product=self.product,
            node=self.node,
            reason=ReturnRequest.Reason.OTHER,
        )
        r = self.client.delete(f"{API_V1}/return-requests/{rr.pk}/")
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_twice_second_returns_404(self) -> None:
        """Повторный DELETE удалённой заявки возвращает 404 Not Found."""
        rr = ReturnRequest.objects.create(
            product=self.product,
            node=self.node,
            reason=ReturnRequest.Reason.OTHER,
        )
        url = f"{API_V1}/return-requests/{rr.pk}/"

        r1 = self.client.delete(url)
        r2 = self.client.delete(url)

        self.assertEqual(r1.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(r2.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_makes_resource_unreachable(self) -> None:
        """После DELETE заявка недоступна через GET."""
        rr = ReturnRequest.objects.create(
            product=self.product,
            node=self.node,
            reason=ReturnRequest.Reason.WARRANTY,
        )
        url = f"{API_V1}/return-requests/{rr.pk}/"

        self.client.delete(url)
        r = self.client.get(url)

        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)
