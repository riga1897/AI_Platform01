"""
Тесты для B2B-портала: RFQ, supplier catalog.

Покрывают:
- SupplierCatalogViewSet (list/retrieve, публичный доступ, пустой каталог)
- RFQViewSet (list, create, retrieve, update, delete, set-status)
- Права доступа: аноним → 401/200, B2B-пользователь, сотрудник
- Изоляция данных: B2B-пользователь не видит чужие RFQ (404 при retrieve)
- HTTP-методы: PUT/PATCH на action-эндпоинтах (set-status) → 405

Используют APITestCase для совместимости с python manage.py test и pytest.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import (
    RFQ,
    NetworkNode,
    Organization,
    Product,
    RFQItem,
    UserProfile,
)
from network.tests.factories import (
    FactoryNodeFactory,
    IndividualEntrepreneurFactory,
    OrganizationFactory,
    ProductFactory,
    RetailNetworkFactory,
    UserFactory,
)


def _make_customer_user() -> User:
    """Создаёт пользователя с типом CUSTOMER (не может работать с RFQ)."""
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.CUSTOMER
    profile.save()
    return user

API_V1 = "/api/v1"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_b2b_user(organization: Organization | None = None) -> User:
    """Создаёт пользователя с типом B2B и привязкой к организации."""
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.B2B
    profile.organization = organization
    profile.save()
    return user


def _make_employee_user(node: NetworkNode | None = None) -> User:
    """Создаёт пользователя-сотрудника узла сети."""
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.EMPLOYEE
    profile.node = node
    profile.save()
    return user


def _make_product(node: NetworkNode, stock: int = 10) -> Product:
    product = ProductFactory(network_node=node, release_date=date(2024, 1, 15))
    product.stock = stock
    product.save(update_fields=["stock"])
    return product


# ---------------------------------------------------------------------------
# SupplierCatalogViewSet
# ---------------------------------------------------------------------------


class TestSupplierCatalogEmpty(APITestCase):
    """Каталог поставщиков — пустое состояние (товаров нет вообще)."""

    def test_empty_catalog_returns_200_with_empty_list(self) -> None:
        """Каталог без товаров возвращает 200 и пустой список."""
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(list(response.data), [])

    def test_empty_catalog_authenticated_returns_200_with_empty_list(self) -> None:
        """Авторизованный пользователь получает тот же пустой список."""
        user = UserFactory(is_active=True)
        self.client.force_authenticate(user=user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(list(response.data), [])


class TestSupplierCatalogList(APITestCase):
    """Тесты публичного каталога поставщиков."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.product_in_stock = _make_product(self.node, stock=5)
        self.product_out_of_stock = _make_product(self.node, stock=0)

    def test_list_returns_200_unauthenticated(self) -> None:
        """Каталог доступен без авторизации."""
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_returns_200_authenticated(self) -> None:
        """Каталог доступен при авторизации."""
        user = UserFactory(is_active=True)
        self.client.force_authenticate(user=user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_excludes_out_of_stock(self) -> None:
        """Товары без остатка не попадают в каталог."""
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        ids = [item["id"] for item in response.data]
        self.assertIn(self.product_in_stock.pk, ids)
        self.assertNotIn(self.product_out_of_stock.pk, ids)

    def test_retrieve_returns_200(self) -> None:
        """Детали товара доступны без авторизации."""
        response = self.client.get(f"{API_V1}/supplier-catalog/{self.product_in_stock.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.product_in_stock.pk)

    def test_retrieve_out_of_stock_returns_404(self) -> None:
        """Товар с нулевым остатком не доступен по id в каталоге."""
        response = self.client.get(f"{API_V1}/supplier-catalog/{self.product_out_of_stock.pk}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_response_has_expected_fields(self) -> None:
        """Ответ содержит ожидаемые поля, включая вложенный supplier."""
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        item = next(i for i in response.data if i["id"] == self.product_in_stock.pk)
        for field in ("id", "name", "model", "price", "stock", "network_node", "supplier"):
            self.assertIn(field, item)

    def test_list_response_includes_nested_supplier(self) -> None:
        """В товаре каталога есть nested supplier с id/name/node_type/city/country."""
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        item = next(i for i in response.data if i["id"] == self.product_in_stock.pk)
        supplier = item["supplier"]
        self.assertIsNotNone(supplier)
        self.assertEqual(supplier["id"], self.node.pk)
        self.assertEqual(supplier["name"], self.node.name)
        for field in ("id", "name", "node_type", "node_type_display", "city", "country"):
            self.assertIn(field, supplier)

    def test_retrieve_response_includes_nested_supplier(self) -> None:
        """Детальный ответ тоже содержит nested supplier."""
        response = self.client.get(f"{API_V1}/supplier-catalog/{self.product_in_stock.pk}/")
        self.assertIsNotNone(response.data["supplier"])
        self.assertEqual(response.data["supplier"]["id"], self.node.pk)


class TestSupplierCatalogFilters(APITestCase):
    """
    Регрессионные тесты на фильтры B2B-каталога.

    Закрепляют поведение query-параметров `node_type` и `hierarchy_level`,
    чтобы случайный регресс не «терял» фильтрацию (см. инцидент после
    рефактора SupplierCatalogViewSet).
    """

    def setUp(self) -> None:
        self.factory_node = FactoryNodeFactory()
        self.retail_l1_node = RetailNetworkFactory(supplier=self.factory_node)
        self.ie_l1_node = IndividualEntrepreneurFactory(supplier=self.factory_node)
        self.ie_l2_node = IndividualEntrepreneurFactory(supplier=self.retail_l1_node)
        # Розничная сеть на L2 — нужна, чтобы отделить «фильтр по hierarchy_level»
        # от «фильтр по node_type+hierarchy_level» в комбинированном тесте.
        self.retail_l2_node = RetailNetworkFactory(supplier=self.retail_l1_node)

        self.product_factory = _make_product(self.factory_node, stock=5)
        self.product_retail_l1 = _make_product(self.retail_l1_node, stock=3)
        self.product_ie_l1 = _make_product(self.ie_l1_node, stock=2)
        self.product_ie_l2 = _make_product(self.ie_l2_node, stock=4)
        self.product_retail_l2 = _make_product(self.retail_l2_node, stock=1)

    def _ids(self, response) -> list[int]:
        return [item["id"] for item in response.data]

    def test_no_params_returns_all_in_stock(self) -> None:
        """Без фильтров — ровно все 5 товаров в наличии (точное совпадение)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = self._ids(response)
        self.assertCountEqual(
            ids,
            [
                self.product_factory.pk,
                self.product_retail_l1.pk,
                self.product_ie_l1.pk,
                self.product_ie_l2.pk,
                self.product_retail_l2.pk,
            ],
        )

    def test_filter_by_node_type_factory(self) -> None:
        """?node_type=FACTORY возвращает только товары заводов."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?node_type=FACTORY")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = self._ids(response)
        self.assertEqual(ids, [self.product_factory.pk])

    def test_filter_by_node_type_individual_entrepreneur(self) -> None:
        """?node_type=INDIVIDUAL_ENTREPRENEUR — только товары ИП (на любом уровне)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?node_type=INDIVIDUAL_ENTREPRENEUR")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = self._ids(response)
        self.assertCountEqual(ids, [self.product_ie_l1.pk, self.product_ie_l2.pk])

    def test_filter_by_hierarchy_level_zero(self) -> None:
        """?hierarchy_level=0 — только товары узлов уровня 0 (заводы)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?hierarchy_level=0")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = self._ids(response)
        self.assertEqual(ids, [self.product_factory.pk])

    def test_filter_by_hierarchy_level_two(self) -> None:
        """?hierarchy_level=2 — оба товара уровня 2 (ИП и розничная сеть)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?hierarchy_level=2")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = self._ids(response)
        self.assertCountEqual(ids, [self.product_ie_l2.pk, self.product_retail_l2.pk])

    def test_filter_by_node_type_and_hierarchy_level_combo(self) -> None:
        """
        Комбинация node_type=ИП + hierarchy_level=2 — только ИП на L2.

        В фикстуре есть и розничная сеть на L2 — она должна быть отфильтрована
        по node_type. Это закрывает false-positive: «code тихо игнорирует
        node_type, когда передан hierarchy_level».
        """
        response = self.client.get(
            f"{API_V1}/supplier-catalog/?node_type=INDIVIDUAL_ENTREPRENEUR&hierarchy_level=2"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = self._ids(response)
        self.assertEqual(ids, [self.product_ie_l2.pk])
        self.assertNotIn(self.product_retail_l2.pk, ids)

    def test_filter_by_invalid_hierarchy_level_is_ignored(self) -> None:
        """Мусорный hierarchy_level=abc — 200, фильтр игнорируется (try/except)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?hierarchy_level=abc")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = self._ids(response)
        self.assertEqual(len(ids), 5)

    def test_filter_by_invalid_node_type_returns_empty(self) -> None:
        """Несуществующий node_type — 200 и пустой список (фильтр применён буквально)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?node_type=NOT_A_TYPE")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self._ids(response), [])


class TestSupplierCatalogSearch(APITestCase):
    """
    Регрессионные тесты на поиск по названию (?search=...) в B2B-каталоге.

    Фиксируют поведение query-параметра `search` (name__icontains),
    чтобы случайный рефактор не сломал поиск незаметно.
    """

    def setUp(self) -> None:
        self.factory_node = FactoryNodeFactory()
        self.ie_node = IndividualEntrepreneurFactory(supplier=self.factory_node)

        self.product_alpha = ProductFactory(
            network_node=self.factory_node,
            name="Alpha Widget Pro",
            release_date=date(2024, 1, 15),
        )
        self.product_alpha.stock = 10
        self.product_alpha.save(update_fields=["stock"])

        self.product_beta = ProductFactory(
            network_node=self.factory_node,
            name="Beta Gadget",
            release_date=date(2024, 1, 15),
        )
        self.product_beta.stock = 5
        self.product_beta.save(update_fields=["stock"])

        self.product_alpha_ie = ProductFactory(
            network_node=self.ie_node,
            name="alpha connector mini",
            release_date=date(2024, 1, 15),
        )
        self.product_alpha_ie.stock = 3
        self.product_alpha_ie.save(update_fields=["stock"])

    def _ids(self, response) -> list[int]:
        return [item["id"] for item in response.data]

    def test_search_returns_matching_products(self) -> None:
        """?search=alpha возвращает только товары, чьё имя содержит «alpha» (case-insensitive)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?search=alpha")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = self._ids(response)
        self.assertIn(self.product_alpha.pk, ids)
        self.assertIn(self.product_alpha_ie.pk, ids)
        self.assertNotIn(self.product_beta.pk, ids)

    def test_search_is_case_insensitive(self) -> None:
        """?search=ALPHA и ?search=alpha дают одинаковый результат."""
        response_lower = self.client.get(f"{API_V1}/supplier-catalog/?search=alpha")
        response_upper = self.client.get(f"{API_V1}/supplier-catalog/?search=ALPHA")
        self.assertEqual(response_lower.status_code, status.HTTP_200_OK)
        self.assertEqual(response_upper.status_code, status.HTTP_200_OK)
        self.assertCountEqual(self._ids(response_lower), self._ids(response_upper))

    def test_search_no_match_returns_empty_200(self) -> None:
        """?search=<подстрока, которой нет> — 200 и пустой список."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?search=zzznomatch")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self._ids(response), [])

    def test_search_empty_string_returns_all_in_stock(self) -> None:
        """?search= (пусто) ведёт себя как «без фильтра» — возвращает все товары в наличии."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?search=")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = self._ids(response)
        self.assertCountEqual(
            ids,
            [self.product_alpha.pk, self.product_beta.pk, self.product_alpha_ie.pk],
        )

    def test_search_combined_with_node_type(self) -> None:
        """
        ?search=alpha&node_type=FACTORY — пересечение фильтров.

        Должен вернуть только «Alpha Widget Pro» (завод),
        но не «alpha connector mini» (ИП).
        """
        response = self.client.get(f"{API_V1}/supplier-catalog/?search=alpha&node_type=FACTORY")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = self._ids(response)
        self.assertEqual(ids, [self.product_alpha.pk])
        self.assertNotIn(self.product_alpha_ie.pk, ids)


# ---------------------------------------------------------------------------
# RFQViewSet — list
# ---------------------------------------------------------------------------


class TestRFQViewSetList(APITestCase):
    """Тесты операции list для RFQViewSet."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.org = OrganizationFactory()
        self.b2b_user = _make_b2b_user(self.org)
        self.employee_user = _make_employee_user(self.node)
        self.admin_user = UserFactory(is_active=True, is_staff=True)

    def _make_rfq(self, **kwargs) -> RFQ:
        return RFQ.objects.create(
            supplier_node=self.node,
            buyer_org=self.org,
            buyer_user=self.b2b_user,
            **kwargs,
        )

    def test_list_unauthenticated_returns_401(self) -> None:
        response = self.client.get(f"{API_V1}/rfq/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_list_b2b_sees_own_rfqs(self) -> None:
        self._make_rfq()
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 1)

    def test_list_employee_sees_incoming_rfqs(self) -> None:
        self._make_rfq()
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 1)

    def test_list_admin_sees_all_rfqs(self) -> None:
        self._make_rfq()
        self.client.force_authenticate(user=self.admin_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 1)

    def test_list_b2b_other_org_sees_no_rfqs(self) -> None:
        """B2B-пользователь другой организации не видит чужие заявки."""
        other_org = OrganizationFactory()
        other_user = _make_b2b_user(other_org)
        self._make_rfq()
        self.client.force_authenticate(user=other_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_list_customer_returns_403(self) -> None:
        """CUSTOMER не имеет доступа к списку заявок."""
        customer = _make_customer_user()
        self.client.force_authenticate(user=customer)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


# ---------------------------------------------------------------------------
# RFQViewSet — create
# ---------------------------------------------------------------------------


class TestRFQViewSetCreate(APITestCase):
    """Тесты создания RFQ."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.org = OrganizationFactory()
        self.b2b_user = _make_b2b_user(self.org)
        self.product = _make_product(self.node)

    def _payload(self, **overrides) -> dict:
        payload = {
            "supplier_node": self.node.pk,
            "buyer_org": self.org.pk,
            "status": "DRAFT",
            "note": "Тестовая заявка",
            "items": [
                {"product": self.product.pk, "quantity": 5, "unit_price": "1000.00"},
            ],
        }
        payload.update(overrides)
        return payload

    def test_create_returns_201(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/", self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_unauthenticated_returns_401(self) -> None:
        response = self.client.post(f"{API_V1}/rfq/", self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_sets_buyer_user(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/", self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        rfq = RFQ.objects.get(pk=response.data["id"])
        self.assertEqual(rfq.buyer_user_id, self.b2b_user.pk)

    def test_create_with_items_stores_items(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/", self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        rfq = RFQ.objects.get(pk=response.data["id"])
        self.assertEqual(rfq.items.count(), 1)
        item = rfq.items.first()
        assert item is not None
        self.assertEqual(item.product_id, self.product.pk)
        self.assertEqual(item.quantity, 5)

    def test_create_without_items_is_valid(self) -> None:
        payload = self._payload()
        del payload["items"]
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        rfq = RFQ.objects.get(pk=response.data["id"])
        self.assertEqual(rfq.items.count(), 0)

    def test_create_customer_returns_403(self) -> None:
        """CUSTOMER не может создавать RFQ."""
        customer = _make_customer_user()
        self.client.force_authenticate(user=customer)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/", self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_b2b_buyer_org_forced_to_own_org(self) -> None:
        """B2B: buyer_org принудительно берётся из профиля, подмена другой организацией невозможна."""
        other_org = OrganizationFactory()
        payload = self._payload(buyer_org=other_org.pk)
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        rfq = RFQ.objects.get(pk=response.data["id"])
        self.assertEqual(rfq.buyer_org_id, self.org.pk)


# ---------------------------------------------------------------------------
# RFQViewSet — retrieve / update / delete
# ---------------------------------------------------------------------------


class TestRFQViewSetDetail(APITestCase):
    """Тесты retrieve, update, delete для RFQViewSet."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.org = OrganizationFactory()
        self.b2b_user = _make_b2b_user(self.org)
        self.product = _make_product(self.node)
        self.rfq = RFQ.objects.create(
            supplier_node=self.node,
            buyer_org=self.org,
            buyer_user=self.b2b_user,
            status=RFQ.Status.DRAFT,
        )

    def test_retrieve_returns_200(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/{self.rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.rfq.pk)

    def test_retrieve_has_expected_fields(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/{self.rfq.pk}/")
        for field in ("id", "supplier_node", "buyer_org", "status", "status_display", "items"):
            self.assertIn(field, response.data)

    def test_update_draft_returns_200(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        payload = {
            "supplier_node": self.node.pk,
            "buyer_org": self.org.pk,
            "status": "DRAFT",
            "note": "Обновлённое примечание",
        }
        response = self.client.patch(f"{API_V1}/rfq/{self.rfq.pk}/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_update_non_draft_returns_400(self) -> None:
        self.rfq.status = RFQ.Status.SUBMITTED
        self.rfq.save(update_fields=["status"])
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.patch(f"{API_V1}/rfq/{self.rfq.pk}/", {"note": "Х"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_delete_draft_returns_204(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.delete(f"{API_V1}/rfq/{self.rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_submitted_returns_400(self) -> None:
        self.rfq.status = RFQ.Status.SUBMITTED
        self.rfq.save(update_fields=["status"])
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.delete(f"{API_V1}/rfq/{self.rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


# ---------------------------------------------------------------------------
# RFQViewSet — set-status
# ---------------------------------------------------------------------------


class TestRFQSetStatus(APITestCase):
    """Тесты смены статуса RFQ (set-status)."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.org = OrganizationFactory()
        self.b2b_user = _make_b2b_user(self.org)
        self.employee_user = _make_employee_user(self.node)
        self.rfq = RFQ.objects.create(
            supplier_node=self.node,
            buyer_org=self.org,
            buyer_user=self.b2b_user,
            status=RFQ.Status.DRAFT,
        )

    def _set_status_url(self) -> str:
        return f"{API_V1}/rfq/{self.rfq.pk}/set-status/"

    def test_draft_to_submitted_returns_200(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(self._set_status_url(), {"status": "SUBMITTED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.rfq.refresh_from_db()
        self.assertEqual(self.rfq.status, RFQ.Status.SUBMITTED)

    def test_submitted_to_accepted_by_employee(self) -> None:
        self.rfq.status = RFQ.Status.SUBMITTED
        self.rfq.save(update_fields=["status"])
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(
            self._set_status_url(),
            {"status": "ACCEPTED", "supplier_note": "Принято. Доставка — 5 дней."},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.rfq.refresh_from_db()
        self.assertEqual(self.rfq.status, RFQ.Status.ACCEPTED)
        self.assertEqual(self.rfq.supplier_note, "Принято. Доставка — 5 дней.")

    def test_submitted_to_rejected_by_employee(self) -> None:
        self.rfq.status = RFQ.Status.SUBMITTED
        self.rfq.save(update_fields=["status"])
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(
            self._set_status_url(),
            {"status": "REJECTED", "supplier_note": "Нет в наличии."},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.rfq.refresh_from_db()
        self.assertEqual(self.rfq.status, RFQ.Status.REJECTED)

    def test_invalid_transition_returns_400(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(self._set_status_url(), {"status": "ACCEPTED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_accepted_to_anything_returns_400(self) -> None:
        self.rfq.status = RFQ.Status.ACCEPTED
        self.rfq.save(update_fields=["status"])
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(self._set_status_url(), {"status": "DRAFT"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.post(self._set_status_url(), {"status": "SUBMITTED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_set_status_response_contains_rfq_fields(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(self._set_status_url(), {"status": "SUBMITTED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for field in ("id", "status", "status_display", "items"):
            self.assertIn(field, response.data)

    def test_buyer_cannot_accept_submitted_rfq(self) -> None:
        """B2B-покупатель не может принять собственную заявку (только поставщик)."""
        self.rfq.status = RFQ.Status.SUBMITTED
        self.rfq.save(update_fields=["status"])
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(self._set_status_url(), {"status": "ACCEPTED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_supplier_cannot_submit_draft_rfq(self) -> None:
        """Поставщик не может подать заявку — это право покупателя."""
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(self._set_status_url(), {"status": "SUBMITTED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_can_do_any_allowed_transition(self) -> None:
        """Администратор может делать любой допустимый переход."""
        admin_user = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=admin_user)  # type: ignore[arg-type]
        response = self.client.post(self._set_status_url(), {"status": "SUBMITTED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.rfq.refresh_from_db()
        self.assertEqual(self.rfq.status, RFQ.Status.SUBMITTED)

    def test_set_status_customer_returns_403(self) -> None:
        """CUSTOMER не имеет доступа к set-status."""
        customer = _make_customer_user()
        self.client.force_authenticate(user=customer)  # type: ignore[arg-type]
        response = self.client.post(self._set_status_url(), {"status": "SUBMITTED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


# ---------------------------------------------------------------------------
# RFQ model
# ---------------------------------------------------------------------------


class TestRFQDetailIsolation(APITestCase):
    """Изоляция доступа к деталям RFQ — B2B-пользователь не может получить чужую заявку."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.org_a = OrganizationFactory()
        self.org_b = OrganizationFactory()
        self.user_a = _make_b2b_user(self.org_a)
        self.user_b = _make_b2b_user(self.org_b)
        self.rfq = RFQ.objects.create(
            supplier_node=self.node,
            buyer_org=self.org_a,
            buyer_user=self.user_a,
            status=RFQ.Status.DRAFT,
        )

    def test_owner_can_retrieve_own_rfq(self) -> None:
        """Владелец заявки получает её детали."""
        self.client.force_authenticate(user=self.user_a)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/{self.rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.rfq.pk)

    def test_other_b2b_user_cannot_retrieve_foreign_rfq(self) -> None:
        """B2B-пользователь другой организации получает 404 при попытке получить чужую заявку."""
        self.client.force_authenticate(user=self.user_b)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/{self.rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_b2b_user_cannot_update_foreign_rfq(self) -> None:
        """B2B-пользователь другой организации получает 404 при попытке обновить чужую заявку."""
        self.client.force_authenticate(user=self.user_b)  # type: ignore[arg-type]
        response = self.client.patch(
            f"{API_V1}/rfq/{self.rfq.pk}/", {"note": "Подмена"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_b2b_user_cannot_delete_foreign_rfq(self) -> None:
        """B2B-пользователь другой организации получает 404 при попытке удалить чужую заявку."""
        self.client.force_authenticate(user=self.user_b)  # type: ignore[arg-type]
        response = self.client.delete(f"{API_V1}/rfq/{self.rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_employee_from_supplier_node_can_retrieve_incoming_rfq(self) -> None:
        """Сотрудник узла-поставщика видит входящую заявку."""
        employee = _make_employee_user(self.node)
        self.client.force_authenticate(user=employee)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/{self.rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_employee_from_different_node_cannot_retrieve_foreign_rfq(self) -> None:
        """Сотрудник другого узла не видит заявки, адресованные чужому поставщику."""
        other_node = FactoryNodeFactory()
        employee_other = _make_employee_user(other_node)
        self.client.force_authenticate(user=employee_other)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/rfq/{self.rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class TestRFQHttpMethodRestrictions(APITestCase):
    """Проверка HTTP-метода action-эндпоинтов (set-status, accept, reject)."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.org = OrganizationFactory()
        self.b2b_user = _make_b2b_user(self.org)
        self.rfq = RFQ.objects.create(
            supplier_node=self.node,
            buyer_org=self.org,
            buyer_user=self.b2b_user,
            status=RFQ.Status.DRAFT,
        )

    def _set_status_url(self) -> str:
        return f"{API_V1}/rfq/{self.rfq.pk}/set-status/"

    def _accept_url(self) -> str:
        return f"{API_V1}/rfq/{self.rfq.pk}/accept/"

    def _reject_url(self) -> str:
        return f"{API_V1}/rfq/{self.rfq.pk}/reject/"

    def test_put_on_set_status_returns_405(self) -> None:
        """PUT на set-status-эндпоинт возвращает 405 — только POST разрешён."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.put(self._set_status_url(), {"status": "SUBMITTED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_patch_on_set_status_returns_405(self) -> None:
        """PATCH на set-status-эндпоинт возвращает 405 — только POST разрешён."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.patch(self._set_status_url(), {"status": "SUBMITTED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_get_on_set_status_returns_405(self) -> None:
        """GET на set-status-эндпоинт возвращает 405 — только POST разрешён."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(self._set_status_url())
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_put_on_accept_returns_405(self) -> None:
        """PUT на accept-эндпоинт возвращает 405 — только POST разрешён."""
        employee = _make_employee_user(self.node)
        self.client.force_authenticate(user=employee)  # type: ignore[arg-type]
        response = self.client.put(self._accept_url(), {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_put_on_reject_returns_405(self) -> None:
        """PUT на reject-эндпоинт возвращает 405 — только POST разрешён."""
        employee = _make_employee_user(self.node)
        self.client.force_authenticate(user=employee)  # type: ignore[arg-type]
        response = self.client.put(self._reject_url(), {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)


class TestRFQModel(APITestCase):
    """Тесты модели RFQ."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.org = OrganizationFactory()

    def test_rfq_str(self) -> None:
        rfq = RFQ.objects.create(
            supplier_node=self.node,
            buyer_org=self.org,
            status=RFQ.Status.DRAFT,
        )
        self.assertIn("RFQ #", str(rfq))
        self.assertIn(self.org.name, str(rfq))

    def test_rfqitem_line_total(self) -> None:
        product = ProductFactory(network_node=self.node, release_date=date(2024, 1, 1))
        rfq = RFQ.objects.create(
            supplier_node=self.node,
            buyer_org=self.org,
            status=RFQ.Status.DRAFT,
        )
        item = RFQItem.objects.create(rfq=rfq, product=product, quantity=3, unit_price=Decimal("1000.00"))
        self.assertEqual(item.line_total, Decimal("3000.00"))

    def test_rfqitem_str(self) -> None:
        product = ProductFactory(network_node=self.node, release_date=date(2024, 1, 1))
        rfq = RFQ.objects.create(
            supplier_node=self.node,
            buyer_org=self.org,
            status=RFQ.Status.DRAFT,
        )
        item = RFQItem.objects.create(rfq=rfq, product=product, quantity=2, unit_price=Decimal("500.00"))
        self.assertIn("×", str(item))


# ---------------------------------------------------------------------------
# SupplierCatalogViewSet — save-description action
# ---------------------------------------------------------------------------


class TestSaveDescriptionAction(APITestCase):
    """
    Тесты для PATCH /api/v1/supplier-catalog/{id}/save-description/.

    Покрывают:
    - B2B/EMPLOYEE пользователь может сохранить описание (200, данные сохраняются в БД)
    - Анонимный запрос возвращает 401
    - Несуществующий товар возвращает 404
    - Пустая строка принимается (очищает описание)
    - Описание > 5000 символов возвращает 400
    """

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.org = OrganizationFactory()
        self.b2b_user = _make_b2b_user(self.org)
        self.employee_user = _make_employee_user(self.node)
        self.product = _make_product(self.node, stock=5)
        self.product.description = "Исходное описание"
        self.product.save(update_fields=["description"])

    def _url(self, pk: int) -> str:
        return f"{API_V1}/supplier-catalog/{pk}/save-description/"

    def test_b2b_user_can_save_description_returns_200(self) -> None:
        """B2B-пользователь успешно сохраняет описание, возвращается 200."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.patch(self._url(self.product.pk), {"description": "Новое описание"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_b2b_user_description_persists_in_db(self) -> None:
        """После PATCH описание сохраняется в базе данных."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        self.client.patch(self._url(self.product.pk), {"description": "Сохранённое описание"}, format="json")
        self.product.refresh_from_db()
        self.assertEqual(self.product.description, "Сохранённое описание")

    def test_employee_user_can_save_description_returns_200(self) -> None:
        """EMPLOYEE-пользователь успешно сохраняет описание, возвращается 200."""
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.patch(self._url(self.product.pk), {"description": "Описание от сотрудника"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_employee_user_description_persists_in_db(self) -> None:
        """После PATCH от EMPLOYEE описание сохраняется в базе данных."""
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        self.client.patch(self._url(self.product.pk), {"description": "Описание от сотрудника"}, format="json")
        self.product.refresh_from_db()
        self.assertEqual(self.product.description, "Описание от сотрудника")

    def test_unauthenticated_returns_401(self) -> None:
        """Анонимный запрос возвращает 401 Unauthorized."""
        response = self.client.patch(self._url(self.product.pk), {"description": "Тест"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_nonexistent_product_returns_404(self) -> None:
        """Запрос на несуществующий товар возвращает 404."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.patch(self._url(99999999), {"description": "Тест"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_empty_string_accepted_clears_description(self) -> None:
        """Пустая строка принимается (200) и очищает описание."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.patch(self._url(self.product.pk), {"description": ""}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.product.refresh_from_db()
        self.assertEqual(self.product.description, "")

    def test_description_over_5000_chars_returns_400(self) -> None:
        """Описание длиннее 5000 символов возвращает 400 Bad Request."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        long_description = "а" * 5001
        response = self.client.patch(self._url(self.product.pk), {"description": long_description}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_description_at_5000_chars_is_accepted(self) -> None:
        """Описание ровно 5000 символов принимается (200)."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        exact_description = "б" * 5000
        response = self.client.patch(self._url(self.product.pk), {"description": exact_description}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.product.refresh_from_db()
        self.assertEqual(len(self.product.description), 5000)

    def test_response_contains_product_fields(self) -> None:
        """Успешный ответ содержит поля товара (id, name, description)."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.patch(self._url(self.product.pk), {"description": "Ответ с полями"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.product.pk)
        self.assertEqual(response.data["description"], "Ответ с полями")

    def test_out_of_stock_product_can_have_description_saved(self) -> None:
        """Описание можно сохранить даже для товара с нулевым остатком (не фильтруется как в list)."""
        out_of_stock_product = _make_product(self.node, stock=0)
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.patch(
            self._url(out_of_stock_product.pk), {"description": "Описание товара без остатка"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        out_of_stock_product.refresh_from_db()
        self.assertEqual(out_of_stock_product.description, "Описание товара без остатка")
