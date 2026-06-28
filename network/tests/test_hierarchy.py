"""
Тесты для иерархических функций торговой сети.

Покрывают:
- Юнит-тесты build_supplier_chain (корень, середина, лист)
- API: поле supplier_chain в ответах NetworkNode
- API: поле supplier в ответах SupplierCatalog (вложенный SupplierNodeSerializer)
- API: поле supplier_node_chain в ответах RFQ
- API: фильтры ?hierarchy_level= и ?node_type= на /api/v1/supplier-catalog/
"""

from __future__ import annotations

from datetime import date

import pytest
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import (
    NetworkNode,
    Organization,
    Product,
    RFQ,
    UserProfile,
)
from network.services.hierarchy import build_supplier_chain
from network.tests.factories import (
    FactoryNodeFactory,
    IndividualEntrepreneurFactory,
    OrganizationFactory,
    ProductFactory,
    RetailNetworkFactory,
    UserFactory,
)

API_V1 = "/api/v1"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_product(node: NetworkNode, stock: int = 10) -> Product:
    product = ProductFactory(network_node=node, release_date=date(2024, 1, 15))
    product.stock = stock
    product.save(update_fields=["stock"])
    return product


def _make_b2b_user(organization: Organization | None = None):
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.B2B
    profile.organization = organization
    profile.save()
    return user


# ---------------------------------------------------------------------------
# Unit tests: build_supplier_chain
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestBuildSupplierChainUnit:
    """Юнит-тесты функции build_supplier_chain из network.services.hierarchy."""

    def test_none_returns_empty_list(self) -> None:
        """None на входе → пустой список."""
        result = build_supplier_chain(None)
        assert result == []

    def test_root_node_no_supplier_returns_empty_list(self) -> None:
        """Корневой узел (завод без поставщика) → пустой список."""
        factory_node = FactoryNodeFactory(supplier=None)
        result = build_supplier_chain(factory_node)
        assert result == []

    def test_mid_node_returns_chain_with_root(self) -> None:
        """Промежуточный узел (уровень 1) → цепочка из одного корня."""
        factory_node = FactoryNodeFactory(supplier=None)
        retail_node = RetailNetworkFactory(supplier=factory_node)

        result = build_supplier_chain(retail_node)

        assert len(result) == 1
        entry = result[0]
        assert entry["id"] == factory_node.pk
        assert entry["name"] == factory_node.name
        assert entry["node_type"] == factory_node.node_type
        assert entry["hierarchy_level"] == 0

    def test_leaf_node_returns_full_chain_root_first(self) -> None:
        """Листовой узел (уровень 2) → цепочка [корень, промежуточный]."""
        factory_node = FactoryNodeFactory(supplier=None)
        retail_node = RetailNetworkFactory(supplier=factory_node)
        ie_node = IndividualEntrepreneurFactory(supplier=retail_node)

        result = build_supplier_chain(ie_node)

        assert len(result) == 2
        # Корень идёт первым
        assert result[0]["id"] == factory_node.pk
        assert result[0]["hierarchy_level"] == 0
        # Промежуточный — вторым
        assert result[1]["id"] == retail_node.pk
        assert result[1]["hierarchy_level"] == 1

    def test_chain_contains_required_keys(self) -> None:
        """Каждый элемент цепочки содержит id, name, node_type, hierarchy_level."""
        factory_node = FactoryNodeFactory(supplier=None)
        retail_node = RetailNetworkFactory(supplier=factory_node)

        result = build_supplier_chain(retail_node)
        assert len(result) == 1
        keys = set(result[0].keys())
        assert {"id", "name", "node_type", "hierarchy_level"} <= keys

    def test_cycle_guard_does_not_loop_forever(self) -> None:
        """
        Защита от циклов: если в иерархии возник цикл (обход set visited),
        функция завершается без бесконечного цикла.
        """
        # Создаём два узла и вручную формируем цикл на уровне Python-объектов,
        # минуя save (иначе нарушим DB-интегритет).
        node_a = FactoryNodeFactory(supplier=None)
        node_b = RetailNetworkFactory(supplier=node_a)

        # Симулируем цикл: подменяем supplier у node_a прямо в памяти
        node_a.supplier = node_b  # type: ignore[assignment]
        # Не сохраняем в БД — проверяем только логику защиты от цикла в сервисе

        result = build_supplier_chain(node_b)
        # Функция должна завершиться и вернуть хотя бы что-то (не зависнуть)
        assert isinstance(result, list)


# ---------------------------------------------------------------------------
# API tests: NetworkNode — поле supplier_chain
# ---------------------------------------------------------------------------


class TestNetworkNodeSupplierChainAPI(APITestCase):
    """Проверяем, что supplier_chain присутствует в ответах /api/v1/network-nodes/."""

    def setUp(self) -> None:
        self.admin = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.admin)

    def test_factory_node_has_empty_supplier_chain(self) -> None:
        """Узел-завод без поставщика → supplier_chain = []."""
        node = FactoryNodeFactory(supplier=None)
        response = self.client.get(f"{API_V1}/network-nodes/{node.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("supplier_chain", response.data)
        self.assertEqual(response.data["supplier_chain"], [])

    def test_mid_node_supplier_chain_has_one_entry(self) -> None:
        """Узел уровня 1 → supplier_chain содержит корневой узел."""
        factory_node = FactoryNodeFactory(supplier=None)
        retail_node = RetailNetworkFactory(supplier=factory_node)

        response = self.client.get(f"{API_V1}/network-nodes/{retail_node.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        chain = response.data["supplier_chain"]
        self.assertEqual(len(chain), 1)
        self.assertEqual(chain[0]["id"], factory_node.pk)
        self.assertEqual(chain[0]["node_type"], NetworkNode.NodeType.FACTORY)

    def test_leaf_node_supplier_chain_ordered_root_first(self) -> None:
        """Узел уровня 2 → supplier_chain = [корень, промежуточный]."""
        factory_node = FactoryNodeFactory(supplier=None)
        retail_node = RetailNetworkFactory(supplier=factory_node)
        ie_node = IndividualEntrepreneurFactory(supplier=retail_node)

        response = self.client.get(f"{API_V1}/network-nodes/{ie_node.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        chain = response.data["supplier_chain"]
        self.assertEqual(len(chain), 2)
        self.assertEqual(chain[0]["id"], factory_node.pk)
        self.assertEqual(chain[1]["id"], retail_node.pk)

    def test_supplier_chain_entry_fields(self) -> None:
        """Каждый элемент supplier_chain содержит id, name, node_type, hierarchy_level."""
        factory_node = FactoryNodeFactory(supplier=None)
        retail_node = RetailNetworkFactory(supplier=factory_node)

        response = self.client.get(f"{API_V1}/network-nodes/{retail_node.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        entry = response.data["supplier_chain"][0]
        for field in ("id", "name", "node_type", "hierarchy_level"):
            self.assertIn(field, entry)

    def test_list_nodes_all_have_supplier_chain_key(self) -> None:
        """В списке узлов каждый объект содержит ключ supplier_chain."""
        FactoryNodeFactory(supplier=None)
        factory2 = FactoryNodeFactory(supplier=None)
        RetailNetworkFactory(supplier=factory2)

        response = self.client.get(f"{API_V1}/network-nodes/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for item in response.data:
            self.assertIn("supplier_chain", item)


# ---------------------------------------------------------------------------
# API tests: SupplierCatalog — поле supplier (с вложенным supplier_chain)
# ---------------------------------------------------------------------------


class TestSupplierCatalogChain(APITestCase):
    """Проверяем, что /api/v1/supplier-catalog/ содержит supplier_chain в supplier."""

    def setUp(self) -> None:
        self.factory_node = FactoryNodeFactory(supplier=None)
        self.retail_node = RetailNetworkFactory(supplier=self.factory_node)
        self.ie_node = IndividualEntrepreneurFactory(supplier=self.retail_node)

        self.product_on_retail = _make_product(self.retail_node, stock=5)
        self.product_on_ie = _make_product(self.ie_node, stock=3)
        self.product_no_stock = _make_product(self.factory_node, stock=0)

    def test_catalog_item_has_supplier_field(self) -> None:
        """Каждый товар в каталоге содержит поле supplier."""
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for item in response.data:
            self.assertIn("supplier", item)

    def test_supplier_has_supplier_chain_key(self) -> None:
        """Поле supplier содержит supplier_chain."""
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for item in response.data:
            supplier = item["supplier"]
            if supplier is not None:
                self.assertIn("supplier_chain", supplier)

    def test_retail_product_supplier_chain_contains_factory(self) -> None:
        """Товар на retail-узле: supplier_chain содержит factory-узел."""
        response = self.client.get(
            f"{API_V1}/supplier-catalog/{self.product_on_retail.pk}/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        chain = response.data["supplier"]["supplier_chain"]
        self.assertEqual(len(chain), 1)
        self.assertEqual(chain[0]["id"], self.factory_node.pk)

    def test_ie_product_supplier_chain_has_two_entries(self) -> None:
        """Товар на IE-узле: supplier_chain содержит factory и retail."""
        response = self.client.get(
            f"{API_V1}/supplier-catalog/{self.product_on_ie.pk}/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        chain = response.data["supplier"]["supplier_chain"]
        self.assertEqual(len(chain), 2)
        ids = [e["id"] for e in chain]
        self.assertIn(self.factory_node.pk, ids)
        self.assertIn(self.retail_node.pk, ids)
        self.assertEqual(chain[0]["id"], self.factory_node.pk)

    def test_out_of_stock_product_absent_from_catalog(self) -> None:
        """Товар без остатка не виден в каталоге."""
        response = self.client.get(f"{API_V1}/supplier-catalog/")
        ids = [item["id"] for item in response.data]
        self.assertNotIn(self.product_no_stock.pk, ids)


# ---------------------------------------------------------------------------
# API tests: SupplierCatalog — фильтры hierarchy_level и node_type
# ---------------------------------------------------------------------------


class TestSupplierCatalogFilters(APITestCase):
    """Тесты фильтров ?hierarchy_level= и ?node_type= на /api/v1/supplier-catalog/."""

    def setUp(self) -> None:
        self.factory_node = FactoryNodeFactory(supplier=None)
        self.retail_node = RetailNetworkFactory(supplier=self.factory_node)
        self.ie_node = IndividualEntrepreneurFactory(supplier=self.retail_node)

        self.factory_product = _make_product(self.factory_node, stock=10)
        self.retail_product = _make_product(self.retail_node, stock=10)
        self.ie_product = _make_product(self.ie_node, stock=10)

    # --- hierarchy_level ---

    def test_filter_hierarchy_level_0_returns_only_factory_products(self) -> None:
        """?hierarchy_level=0 возвращает только товары завода (уровень 0)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?hierarchy_level=0")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.factory_product.pk, ids)
        self.assertNotIn(self.retail_product.pk, ids)
        self.assertNotIn(self.ie_product.pk, ids)

    def test_filter_hierarchy_level_1_returns_only_retail_products(self) -> None:
        """?hierarchy_level=1 возвращает только товары розничной сети (уровень 1)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?hierarchy_level=1")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(self.factory_product.pk, ids)
        self.assertIn(self.retail_product.pk, ids)
        self.assertNotIn(self.ie_product.pk, ids)

    def test_filter_hierarchy_level_2_returns_only_ie_products(self) -> None:
        """?hierarchy_level=2 возвращает только товары ИП (уровень 2)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?hierarchy_level=2")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(self.factory_product.pk, ids)
        self.assertNotIn(self.retail_product.pk, ids)
        self.assertIn(self.ie_product.pk, ids)

    def test_filter_hierarchy_level_invalid_returns_all(self) -> None:
        """?hierarchy_level=не_число → фильтр игнорируется, возвращаются все товары."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?hierarchy_level=abc")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.factory_product.pk, ids)
        self.assertIn(self.retail_product.pk, ids)
        self.assertIn(self.ie_product.pk, ids)

    def test_filter_hierarchy_level_nonexistent_returns_empty(self) -> None:
        """?hierarchy_level=99 → пустой список (нет узлов такого уровня)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?hierarchy_level=99")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(list(response.data), [])

    # --- node_type ---

    def test_filter_node_type_factory_returns_only_factory_products(self) -> None:
        """?node_type=FACTORY возвращает только товары заводов."""
        response = self.client.get(
            f"{API_V1}/supplier-catalog/?node_type={NetworkNode.NodeType.FACTORY}"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.factory_product.pk, ids)
        self.assertNotIn(self.retail_product.pk, ids)
        self.assertNotIn(self.ie_product.pk, ids)

    def test_filter_node_type_retail_network_returns_only_retail_products(self) -> None:
        """?node_type=RETAIL_NETWORK возвращает только товары розничных сетей."""
        response = self.client.get(
            f"{API_V1}/supplier-catalog/?node_type={NetworkNode.NodeType.RETAIL_NETWORK}"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(self.factory_product.pk, ids)
        self.assertIn(self.retail_product.pk, ids)
        self.assertNotIn(self.ie_product.pk, ids)

    def test_filter_node_type_ie_returns_only_ie_products(self) -> None:
        """?node_type=INDIVIDUAL_ENTREPRENEUR возвращает только товары ИП."""
        response = self.client.get(
            f"{API_V1}/supplier-catalog/"
            f"?node_type={NetworkNode.NodeType.INDIVIDUAL_ENTREPRENEUR}"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(self.factory_product.pk, ids)
        self.assertNotIn(self.retail_product.pk, ids)
        self.assertIn(self.ie_product.pk, ids)

    def test_filter_node_type_unknown_returns_empty(self) -> None:
        """?node_type=UNKNOWN → пустой список (нет узлов такого типа)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/?node_type=UNKNOWN")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(list(response.data), [])

    def test_filter_combined_node_type_and_hierarchy_level(self) -> None:
        """Комбинированный фильтр: ?node_type=RETAIL_NETWORK&hierarchy_level=1."""
        response = self.client.get(
            f"{API_V1}/supplier-catalog/"
            f"?node_type={NetworkNode.NodeType.RETAIL_NETWORK}&hierarchy_level=1"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.retail_product.pk, ids)
        self.assertNotIn(self.factory_product.pk, ids)
        self.assertNotIn(self.ie_product.pk, ids)


# ---------------------------------------------------------------------------
# API tests: RFQ — поле supplier_node_chain
# ---------------------------------------------------------------------------


class TestRFQSupplierNodeChain(APITestCase):
    """Проверяем, что /api/v1/rfq/ содержит поле supplier_node_chain."""

    def setUp(self) -> None:
        self.factory_node = FactoryNodeFactory(supplier=None)
        self.retail_node = RetailNetworkFactory(supplier=self.factory_node)
        self.ie_node = IndividualEntrepreneurFactory(supplier=self.retail_node)
        self.org = OrganizationFactory()
        self.b2b_user = _make_b2b_user(organization=self.org)
        self.client.force_authenticate(user=self.b2b_user)

    def _create_rfq(self, supplier_node: NetworkNode) -> RFQ:
        return RFQ.objects.create(
            supplier_node=supplier_node,
            buyer_org=self.org,
            buyer_user=self.b2b_user,
            status=RFQ.Status.DRAFT,
        )

    def test_rfq_response_contains_supplier_node_chain_key(self) -> None:
        """Ответ RFQ содержит поле supplier_node_chain."""
        rfq = self._create_rfq(self.retail_node)
        response = self.client.get(f"{API_V1}/rfq/{rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("supplier_node_chain", response.data)

    def test_rfq_with_factory_supplier_has_empty_chain(self) -> None:
        """RFQ, адресованный заводу (без поставщика), → supplier_node_chain = []."""
        rfq = self._create_rfq(self.factory_node)
        response = self.client.get(f"{API_V1}/rfq/{rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["supplier_node_chain"], [])

    def test_rfq_with_retail_supplier_chain_has_factory(self) -> None:
        """RFQ, адресованный retail-узлу → supplier_node_chain содержит factory."""
        rfq = self._create_rfq(self.retail_node)
        response = self.client.get(f"{API_V1}/rfq/{rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        chain = response.data["supplier_node_chain"]
        self.assertEqual(len(chain), 1)
        self.assertEqual(chain[0]["id"], self.factory_node.pk)
        self.assertEqual(chain[0]["node_type"], NetworkNode.NodeType.FACTORY)

    def test_rfq_with_ie_supplier_chain_has_two_ancestors(self) -> None:
        """RFQ, адресованный IE-узлу → supplier_node_chain = [factory, retail]."""
        rfq = self._create_rfq(self.ie_node)
        response = self.client.get(f"{API_V1}/rfq/{rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        chain = response.data["supplier_node_chain"]
        self.assertEqual(len(chain), 2)
        self.assertEqual(chain[0]["id"], self.factory_node.pk)
        self.assertEqual(chain[1]["id"], self.retail_node.pk)

    def test_rfq_list_all_have_supplier_node_chain_key(self) -> None:
        """В списке RFQ каждый объект содержит ключ supplier_node_chain."""
        self._create_rfq(self.factory_node)
        self._create_rfq(self.retail_node)
        response = self.client.get(f"{API_V1}/rfq/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for item in response.data:
            self.assertIn("supplier_node_chain", item)

    def test_supplier_node_chain_entry_has_required_fields(self) -> None:
        """Каждый элемент supplier_node_chain содержит id, name, node_type, hierarchy_level."""
        rfq = self._create_rfq(self.ie_node)
        response = self.client.get(f"{API_V1}/rfq/{rfq.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        chain = response.data["supplier_node_chain"]
        for entry in chain:
            for field in ("id", "name", "node_type", "hierarchy_level"):
                self.assertIn(field, entry)
