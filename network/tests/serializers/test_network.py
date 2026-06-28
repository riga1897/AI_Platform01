"""
Тесты сериализаторов узлов торговой сети:
NetworkNodeSerializer, NetworkNodeCreateUpdateSerializer.
"""

from __future__ import annotations

import pytest

from network.models import NetworkNode
from network.serializers.network import (
    NetworkNodeCreateUpdateSerializer,
    NetworkNodeSerializer,
)
from network.tests.factories import (
    FactoryNodeFactory,
    ProductFactory,
    RetailNetworkFactory,
)


# ---------------------------------------------------------------------------
# NetworkNodeSerializer (read)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestNetworkNodeSerializer:
    """Тесты сериализатора NetworkNodeSerializer."""

    def test_serialization(self) -> None:
        factory_node = FactoryNodeFactory(name="Тестовый завод")
        data = NetworkNodeSerializer(factory_node).data

        assert data["name"] == "Тестовый завод"
        assert data["node_type"] == NetworkNode.NodeType.FACTORY
        assert data["hierarchy_level"] == 0
        assert data["supplier"] is None

    def test_fields_present(self) -> None:
        node = FactoryNodeFactory()
        data = NetworkNodeSerializer(node).data
        expected = {
            "id", "name", "node_type", "node_type_display", "hierarchy_level",
            "supplier", "supplier_name", "supplier_chain", "clients_count",
            "debt", "email", "country", "city", "street", "house_number",
            "products", "created_at",
        }
        assert expected.issubset(set(data.keys()))

    def test_supplier_name_field(self) -> None:
        factory_node = FactoryNodeFactory(name="Поставщик")
        retail = RetailNetworkFactory(supplier=factory_node)
        assert NetworkNodeSerializer(retail).data["supplier_name"] == "Поставщик"

    def test_supplier_name_none_for_factory(self) -> None:
        factory_node = FactoryNodeFactory()
        assert NetworkNodeSerializer(factory_node).data["supplier_name"] is None

    def test_products_included(self) -> None:
        node = FactoryNodeFactory()
        ProductFactory(network_node=node, name="Тест-продукт")
        data = NetworkNodeSerializer(node).data
        assert len(data["products"]) == 1
        assert data["products"][0]["name"] == "Тест-продукт"

    def test_node_type_display_is_human_readable(self) -> None:
        node = FactoryNodeFactory()
        data = NetworkNodeSerializer(node).data
        assert data["node_type_display"] != ""
        assert data["node_type_display"] != NetworkNode.NodeType.FACTORY

    def test_clients_count_zero_for_factory(self) -> None:
        node = FactoryNodeFactory()
        assert NetworkNodeSerializer(node).data["clients_count"] == 0

    def test_clients_count_nonzero(self) -> None:
        factory_node = FactoryNodeFactory()
        RetailNetworkFactory(supplier=factory_node)
        RetailNetworkFactory(supplier=factory_node)
        assert NetworkNodeSerializer(factory_node).data["clients_count"] == 2

    def test_supplier_chain_empty_for_factory(self) -> None:
        node = FactoryNodeFactory()
        assert NetworkNodeSerializer(node).data["supplier_chain"] == []

    def test_hierarchy_level_increments(self) -> None:
        factory_node = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory_node)
        assert NetworkNodeSerializer(retail).data["hierarchy_level"] == 1

    def test_debt_is_read_only_meta(self) -> None:
        assert "debt" in NetworkNodeSerializer.Meta.read_only_fields  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# NetworkNodeCreateUpdateSerializer (write)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestNetworkNodeCreateUpdateSerializer:
    """Тесты сериализатора для создания/обновления."""

    def test_debt_is_read_only(self) -> None:
        assert "debt" in NetworkNodeCreateUpdateSerializer().Meta.read_only_fields

    def test_hierarchy_level_is_read_only(self) -> None:
        assert "hierarchy_level" in NetworkNodeCreateUpdateSerializer().Meta.read_only_fields

    def test_created_at_is_read_only(self) -> None:
        assert "created_at" in NetworkNodeCreateUpdateSerializer().Meta.read_only_fields

    def test_valid_factory_data(self) -> None:
        data = {
            "name": "Новый завод",
            "node_type": NetworkNode.NodeType.FACTORY,
            "email": "new@factory.com",
            "country": "Россия",
            "city": "Москва",
            "street": "Ленина",
            "house_number": "1",
        }
        s = NetworkNodeCreateUpdateSerializer(data=data)
        assert s.is_valid(), s.errors

    def test_valid_retail_data(self) -> None:
        factory_node = FactoryNodeFactory()
        data = {
            "name": "Новая сеть",
            "node_type": NetworkNode.NodeType.RETAIL_NETWORK,
            "email": "new@retail.com",
            "country": "Россия",
            "city": "Москва",
            "street": "Ленина",
            "house_number": "2",
            "supplier": factory_node.pk,  # type: ignore[attr-defined]
        }
        s = NetworkNodeCreateUpdateSerializer(data=data)
        assert s.is_valid(), s.errors

    def test_debt_cannot_be_set_via_serializer(self) -> None:
        data = {
            "name": "Завод",
            "node_type": NetworkNode.NodeType.FACTORY,
            "email": "test@test.com",
            "country": "Россия",
            "city": "Москва",
            "street": "Ленина",
            "house_number": "1",
            "debt": "99999.99",
        }
        s = NetworkNodeCreateUpdateSerializer(data=data)
        assert s.is_valid()
        assert "debt" not in s.validated_data

    def test_hierarchy_level_cannot_be_set_via_serializer(self) -> None:
        data = {
            "name": "Завод",
            "node_type": NetworkNode.NodeType.FACTORY,
            "email": "t@t.com",
            "country": "Россия",
            "city": "Москва",
            "street": "Ленина",
            "house_number": "1",
            "hierarchy_level": 99,
        }
        s = NetworkNodeCreateUpdateSerializer(data=data)
        assert s.is_valid()
        assert "hierarchy_level" not in s.validated_data
