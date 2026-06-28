"""
Тесты ViewSet'ов для узлов торговой сети (network.views.network).

Покрывают: list, retrieve, create, update, partial_update, delete
и проверки прав доступа (неаутентифицированный → 401).

Используют APITestCase для совместимости с python manage.py test и pytest.
"""

from __future__ import annotations

from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from network.models import NetworkNode
from network.tests.factories import (
    FactoryNodeFactory,
    IndividualEntrepreneurFactory,
    RetailNetworkFactory,
    UserFactory,
)

API_V1 = "/api/v1"


class TestNetworkNodeViewSetList(APITestCase):
    """Тесты операции list для NetworkNodeViewSet."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_list_returns_200(self) -> None:
        response = self.client.get(f"{API_V1}/network-nodes/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_returns_all_nodes(self) -> None:
        FactoryNodeFactory()
        RetailNetworkFactory()
        IndividualEntrepreneurFactory()

        response = self.client.get(f"{API_V1}/network-nodes/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 3)

    def test_list_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/network-nodes/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_list_inactive_user_returns_403(self) -> None:
        inactive = UserFactory(is_active=False)
        self.client.force_authenticate(user=inactive)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/network-nodes/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_filter_by_country(self) -> None:
        FactoryNodeFactory(country="Россия")
        FactoryNodeFactory(country="Германия")

        response = self.client.get(f"{API_V1}/network-nodes/?country=Германия")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for node in response.data:
            self.assertEqual(node["country"], "Германия")

    def test_list_response_contains_expected_fields(self) -> None:
        FactoryNodeFactory()
        response = self.client.get(f"{API_V1}/network-nodes/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        node = response.data[0]
        self.assertIn("id", node)
        self.assertIn("name", node)
        self.assertIn("node_type", node)
        self.assertIn("hierarchy_level", node)


class TestNetworkNodeFilterFields(APITestCase):
    """Тесты фильтрации NetworkNode по полям country, city, node_type."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    # --- country (iexact) ---

    def test_filter_country_returns_only_matching_nodes(self) -> None:
        FactoryNodeFactory(country="Россия")
        FactoryNodeFactory(country="Германия")

        response = self.client.get(f"{API_V1}/network-nodes/?country=Россия")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        countries = [node["country"] for node in response.data]
        self.assertIn("Россия", countries)
        self.assertNotIn("Германия", countries)

    def test_filter_country_is_case_insensitive(self) -> None:
        FactoryNodeFactory(country="Россия")
        FactoryNodeFactory(country="Германия")

        response = self.client.get(f"{API_V1}/network-nodes/?country=россия")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(len(response.data) >= 1)
        for node in response.data:
            self.assertEqual(node["country"].lower(), "россия")

    def test_filter_country_no_match_returns_empty(self) -> None:
        FactoryNodeFactory(country="Россия")

        response = self.client.get(f"{API_V1}/network-nodes/?country=Франция")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    # --- city (icontains) ---

    def test_filter_city_returns_only_matching_nodes(self) -> None:
        FactoryNodeFactory(city="Москва")
        FactoryNodeFactory(city="Санкт-Петербург")

        response = self.client.get(f"{API_V1}/network-nodes/?city=Москва")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        cities = [node["city"] for node in response.data]
        self.assertIn("Москва", cities)
        self.assertNotIn("Санкт-Петербург", cities)

    def test_filter_city_is_partial_match(self) -> None:
        FactoryNodeFactory(city="Нижний Новгород")
        FactoryNodeFactory(city="Великий Новгород")
        FactoryNodeFactory(city="Казань")

        response = self.client.get(f"{API_V1}/network-nodes/?city=Новгород")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        cities = [node["city"] for node in response.data]
        self.assertIn("Нижний Новгород", cities)
        self.assertIn("Великий Новгород", cities)
        self.assertNotIn("Казань", cities)

    def test_filter_city_no_match_returns_empty(self) -> None:
        FactoryNodeFactory(city="Москва")

        response = self.client.get(f"{API_V1}/network-nodes/?city=Владивосток")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    # --- node_type (exact) ---

    def test_filter_node_type_factory_returns_only_factories(self) -> None:
        FactoryNodeFactory()
        FactoryNodeFactory()
        RetailNetworkFactory()
        IndividualEntrepreneurFactory()

        response = self.client.get(f"{API_V1}/network-nodes/?node_type=FACTORY")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(len(response.data) >= 1)
        for node in response.data:
            self.assertEqual(node["node_type"], NetworkNode.NodeType.FACTORY)

    def test_filter_node_type_retail_returns_only_retail(self) -> None:
        FactoryNodeFactory()
        RetailNetworkFactory()
        IndividualEntrepreneurFactory()

        response = self.client.get(f"{API_V1}/network-nodes/?node_type=RETAIL_NETWORK")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(len(response.data) >= 1)
        for node in response.data:
            self.assertEqual(node["node_type"], NetworkNode.NodeType.RETAIL_NETWORK)

    def test_filter_node_type_individual_entrepreneur(self) -> None:
        FactoryNodeFactory()
        RetailNetworkFactory()
        IndividualEntrepreneurFactory()

        response = self.client.get(f"{API_V1}/network-nodes/?node_type=INDIVIDUAL_ENTREPRENEUR")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(len(response.data) >= 1)
        for node in response.data:
            self.assertEqual(node["node_type"], NetworkNode.NodeType.INDIVIDUAL_ENTREPRENEUR)

    def test_filter_node_type_no_match_returns_empty(self) -> None:
        FactoryNodeFactory()

        response = self.client.get(f"{API_V1}/network-nodes/?node_type=INDIVIDUAL_ENTREPRENEUR")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)


class TestNetworkNodeViewSetRetrieve(APITestCase):
    """Тесты операции retrieve для NetworkNodeViewSet."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_retrieve_returns_200(self) -> None:
        node = FactoryNodeFactory(name="Завод Альфа")
        response = self.client.get(f"{API_V1}/network-nodes/{node.pk}/")  # type: ignore[attr-defined]
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_retrieve_returns_correct_node(self) -> None:
        node = FactoryNodeFactory(name="Завод Бета")
        response = self.client.get(f"{API_V1}/network-nodes/{node.pk}/")  # type: ignore[attr-defined]
        self.assertEqual(response.data["name"], "Завод Бета")
        self.assertEqual(response.data["id"], node.pk)  # type: ignore[attr-defined]

    def test_retrieve_factory_has_hierarchy_level_0(self) -> None:
        node = FactoryNodeFactory()
        response = self.client.get(f"{API_V1}/network-nodes/{node.pk}/")  # type: ignore[attr-defined]
        self.assertEqual(response.data["hierarchy_level"], 0)

    def test_retrieve_nonexistent_returns_404(self) -> None:
        response = self.client.get(f"{API_V1}/network-nodes/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_retrieve_unauthenticated_returns_401(self) -> None:
        node = FactoryNodeFactory()
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/network-nodes/{node.pk}/")  # type: ignore[attr-defined]
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestNetworkNodeViewSetCreate(APITestCase):
    """Тесты операции create для NetworkNodeViewSet."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def _factory_data(self, **overrides: object) -> dict:
        data: dict = {
            "name": "Новый завод",
            "node_type": "FACTORY",
            "email": "new@factory.com",
            "country": "Россия",
            "city": "Москва",
            "street": "Ленина",
            "house_number": "1",
        }
        data.update(overrides)
        return data

    def test_create_factory_returns_201(self) -> None:
        response = self.client.post(f"{API_V1}/network-nodes/", self._factory_data())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_factory_sets_hierarchy_level_0(self) -> None:
        response = self.client.post(f"{API_V1}/network-nodes/", self._factory_data())
        self.assertEqual(response.data["hierarchy_level"], 0)

    def test_create_retail_node_with_supplier(self) -> None:
        supplier = FactoryNodeFactory()
        data = self._factory_data(
            name="Розничная сеть",
            node_type="RETAIL_NETWORK",
            email="retail@example.com",
            supplier=supplier.pk,  # type: ignore[attr-defined]
        )
        response = self.client.post(f"{API_V1}/network-nodes/", data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["hierarchy_level"], 1)

    def test_create_missing_required_field_returns_400(self) -> None:
        data = self._factory_data()
        del data["name"]
        response = self.client.post(f"{API_V1}/network-nodes/", data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_debt_field_ignored(self) -> None:
        data = self._factory_data(debt="99999.99")
        response = self.client.post(f"{API_V1}/network-nodes/", data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["debt"], "0.00")

    def test_create_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.post(f"{API_V1}/network-nodes/", self._factory_data())
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestNetworkNodeViewSetUpdate(APITestCase):
    """Тесты операций update и partial_update для NetworkNodeViewSet."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_full_update_returns_200(self) -> None:
        node = FactoryNodeFactory()
        data = {
            "name": "Обновлённый завод",
            "node_type": "FACTORY",
            "email": "updated@factory.com",
            "country": "Россия",
            "city": "Москва",
            "street": "Ленина",
            "house_number": "1",
        }
        response = self.client.put(f"{API_V1}/network-nodes/{node.pk}/", data)  # type: ignore[attr-defined]
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Обновлённый завод")

    def test_partial_update_returns_200(self) -> None:
        node = FactoryNodeFactory()
        response = self.client.patch(
            f"{API_V1}/network-nodes/{node.pk}/",  # type: ignore[attr-defined]
            {"name": "Частично обновлён"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Частично обновлён")

    def test_update_debt_field_is_ignored(self) -> None:
        node = FactoryNodeFactory()
        self.client.patch(
            f"{API_V1}/network-nodes/{node.pk}/",  # type: ignore[attr-defined]
            {"debt": "99999.99"},
        )
        node.refresh_from_db()  # type: ignore[attr-defined]
        self.assertEqual(node.debt, Decimal("0.00"))

    def test_update_unauthenticated_returns_401(self) -> None:
        node = FactoryNodeFactory()
        self.client.force_authenticate(user=None)
        response = self.client.patch(f"{API_V1}/network-nodes/{node.pk}/", {"name": "X"})  # type: ignore[attr-defined]
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestNetworkNodeViewSetDelete(APITestCase):
    """Тесты операции destroy для NetworkNodeViewSet."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_delete_returns_204(self) -> None:
        node = FactoryNodeFactory()
        response = self.client.delete(f"{API_V1}/network-nodes/{node.pk}/")  # type: ignore[attr-defined]
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_removes_node(self) -> None:
        node = FactoryNodeFactory()
        pk = node.pk  # type: ignore[attr-defined]
        self.client.delete(f"{API_V1}/network-nodes/{pk}/")
        self.assertFalse(NetworkNode.objects.filter(pk=pk).exists())

    def test_delete_unauthenticated_returns_401(self) -> None:
        node = FactoryNodeFactory()
        self.client.force_authenticate(user=None)
        response = self.client.delete(f"{API_V1}/network-nodes/{node.pk}/")  # type: ignore[attr-defined]
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_delete_nonexistent_returns_404(self) -> None:
        response = self.client.delete(f"{API_V1}/network-nodes/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
