"""
Тесты scope-фильтрации рабочего места сотрудника.

Проверяет, что API-эндпоинты /api/v1/orders/, /api/v1/inventory/ и
/api/v1/return-requests/ корректно ограничивают данные в зависимости
от узла, к которому привязан сотрудник:

Сценарии:
- L1 (RETAIL_NETWORK): сотрудник видит данные своего узла + всех прямых
  дочерних узлов (тех, у кого supplier = его узел).
- L2 (INDIVIDUAL_ENTREPRENEUR): сотрудник видит только данные своего узла.
- Orphan (без узла): сотрудник видит все данные без ограничений.
- ADMIN / is_staff: видит все данные без ограничений.

Дополнительно покрываются:
- GET /api/v1/me/ — поля node/node_type/node_hierarchy_level для сотрудников.
- Вспомогательная функция get_employee_node_ids().
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from network.models import Inventory, NetworkNode, Order, ReturnRequest, UserProfile
from network.tests.factories import (
    FactoryNodeFactory,
    IndividualEntrepreneurFactory,
    ProductFactory,
    RetailNetworkFactory,
    UserFactory,
)
from network.utils.helpers import get_employee_node_ids

# ---------------------------------------------------------------------------
# URL constants
# ---------------------------------------------------------------------------

ORDERS_URL = "/api/v1/orders/"
INVENTORY_URL = "/api/v1/inventory/"
RETURNS_URL = "/api/v1/return-requests/"
ME_URL = "/api/v1/me/"


# ---------------------------------------------------------------------------
# Shared helper factories
# ---------------------------------------------------------------------------


def _make_employee(node: NetworkNode | None = None) -> object:
    """Create an EMPLOYEE user optionally attached to a node."""
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.EMPLOYEE
    profile.node = node
    profile.save(update_fields=["account_type", "node"])
    return user


def _client_for(user: object) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)  # type: ignore[arg-type]
    return client


def _make_order(node: NetworkNode) -> Order:
    return Order.objects.create(
        seller_node=node,
        status=Order.Status.PENDING,
        total_amount=Decimal("1000.00"),
    )


def _make_inventory(node: NetworkNode) -> Inventory:
    product = ProductFactory(network_node=node)
    return Inventory.objects.create(node=node, product=product, quantity=10)


def _make_return(node: NetworkNode) -> ReturnRequest:
    product = ProductFactory(network_node=node)
    return ReturnRequest.objects.create(
        node=node,
        product=product,
        reason=ReturnRequest.Reason.DEFECT,
        description="Брак",
    )


# ---------------------------------------------------------------------------
# Unit tests: get_employee_node_ids helper
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestGetEmployeeNodeIds:
    """Unit-тесты вспомогательной функции get_employee_node_ids."""

    def test_staff_user_returns_none(self) -> None:
        """is_staff=True → без ограничений."""
        user = UserFactory(is_active=True, is_staff=True)
        assert get_employee_node_ids(user) is None  # type: ignore[arg-type]

    def test_admin_account_type_returns_none(self) -> None:
        """ADMIN account_type → без ограничений."""
        user = UserFactory(is_active=True, is_staff=False)
        user.profile.account_type = UserProfile.AccountType.ADMIN
        user.profile.save()
        assert get_employee_node_ids(user) is None  # type: ignore[arg-type]

    def test_customer_returns_none(self) -> None:
        """CUSTOMER → без ограничений."""
        user = UserFactory(is_active=True, is_staff=False)
        assert get_employee_node_ids(user) is None  # type: ignore[arg-type]

    def test_orphan_employee_returns_none(self) -> None:
        """EMPLOYEE без узла → без ограничений."""
        user = _make_employee(node=None)
        assert get_employee_node_ids(user) is None  # type: ignore[arg-type]

    def test_l2_employee_returns_own_node_only(self) -> None:
        """EMPLOYEE с узлом INDIVIDUAL_ENTREPRENEUR → список из одного ID."""
        factory = FactoryNodeFactory()
        ie_node = IndividualEntrepreneurFactory(supplier=factory)
        user = _make_employee(node=ie_node)

        result = get_employee_node_ids(user)  # type: ignore[arg-type]

        assert result == [ie_node.pk]

    def test_l1_employee_returns_own_plus_children(self) -> None:
        """EMPLOYEE с узлом RETAIL_NETWORK → собственный узел + прямые дочерние."""
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        child_a = IndividualEntrepreneurFactory(supplier=retail)
        child_b = IndividualEntrepreneurFactory(supplier=retail)
        unrelated = IndividualEntrepreneurFactory(supplier=factory)
        user = _make_employee(node=retail)

        result = get_employee_node_ids(user)  # type: ignore[arg-type]

        assert result is not None
        assert set(result) == {retail.pk, child_a.pk, child_b.pk}
        assert unrelated.pk not in result

    def test_l1_employee_no_children_returns_own_node(self) -> None:
        """L1-сотрудник без дочерних узлов → список из одного ID (своего)."""
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        user = _make_employee(node=retail)

        result = get_employee_node_ids(user)  # type: ignore[arg-type]

        assert result == [retail.pk]

    def test_factory_employee_returns_none(self) -> None:
        """EMPLOYEE с узлом FACTORY → без ограничений (необычный случай)."""
        factory_node = FactoryNodeFactory()
        user = _make_employee(node=factory_node)

        result = get_employee_node_ids(user)  # type: ignore[arg-type]

        assert result is None


# ---------------------------------------------------------------------------
# GET /api/v1/me/ — node fields for employees
# ---------------------------------------------------------------------------


def _make_employee_2fa(node: NetworkNode | None = None) -> object:
    """Create an EMPLOYEE user with 2FA enabled (required for /api/v1/me/)."""
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.EMPLOYEE
    profile.node = node
    profile.two_factor_enabled = True
    profile.save(update_fields=["account_type", "node", "two_factor_enabled"])
    return user


@pytest.mark.django_db
class TestMeNodeFields:
    """Поля node_* в /api/v1/me/ для EMPLOYEE-пользователей.

    /api/v1/me/ применяет Requires2FA — для EMPLOYEE нужен two_factor_enabled=True.
    """

    def test_employee_with_node_has_node_fields(self) -> None:
        """Сотрудник с узлом видит node_name, node_type, node_hierarchy_level."""
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        user = _make_employee_2fa(node=retail)

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["node"] == retail.pk
        assert response.data["node_name"] == retail.name
        assert response.data["node_type"] == NetworkNode.NodeType.RETAIL_NETWORK
        assert response.data["node_hierarchy_level"] == retail.hierarchy_level

    def test_employee_without_node_has_null_node_fields(self) -> None:
        """Orphan-сотрудник: node-поля равны null."""
        user = _make_employee_2fa(node=None)

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["node"] is None
        assert response.data["node_name"] is None
        assert response.data["node_type"] is None
        assert response.data["node_hierarchy_level"] is None

    def test_l2_employee_node_type_is_ie(self) -> None:
        """L2-сотрудник: node_type = INDIVIDUAL_ENTREPRENEUR."""
        factory = FactoryNodeFactory()
        ie_node = IndividualEntrepreneurFactory(supplier=factory)
        user = _make_employee_2fa(node=ie_node)

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["node_type"] == NetworkNode.NodeType.INDIVIDUAL_ENTREPRENEUR

    def test_employee_without_2fa_gets_403_on_me(self) -> None:
        """EMPLOYEE без 2FA → 403 на /api/v1/me/ (Requires2FA guard)."""
        user = _make_employee(node=None)

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_403_FORBIDDEN


# ---------------------------------------------------------------------------
# Orders scope filtering — /api/v1/orders/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestOrderScopeL2:
    """L2-сотрудник (INDIVIDUAL_ENTREPRENEUR): видит только заказы своего узла."""

    def test_l2_sees_only_own_node_orders(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie_a = IndividualEntrepreneurFactory(supplier=retail)
        ie_b = IndividualEntrepreneurFactory(supplier=retail)

        user = _make_employee(node=ie_a)

        _make_order(ie_a)
        _make_order(ie_a)
        other = _make_order(ie_b)

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = [row["id"] for row in response.data]
        assert len(ids) == 2
        assert other.pk not in ids

    def test_l2_does_not_see_parent_node_orders(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie_a = IndividualEntrepreneurFactory(supplier=retail)

        user = _make_employee(node=ie_a)

        parent_order = _make_order(retail)

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = [row["id"] for row in response.data]
        assert parent_order.pk not in ids

    def test_l2_empty_when_no_orders_for_own_node(self) -> None:
        factory = FactoryNodeFactory()
        ie_node = IndividualEntrepreneurFactory(supplier=factory)
        other_ie = IndividualEntrepreneurFactory(supplier=factory)
        user = _make_employee(node=ie_node)

        _make_order(other_ie)

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data == []


@pytest.mark.django_db
class TestOrderScopeL1:
    """L1-сотрудник (RETAIL_NETWORK): видит заказы своего узла и дочерних."""

    def test_l1_sees_own_and_child_orders(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie_a = IndividualEntrepreneurFactory(supplier=retail)
        ie_b = IndividualEntrepreneurFactory(supplier=retail)
        other_retail = RetailNetworkFactory(supplier=factory)
        other_ie = IndividualEntrepreneurFactory(supplier=other_retail)

        user = _make_employee(node=retail)

        o_retail = _make_order(retail)
        o_ie_a = _make_order(ie_a)
        o_ie_b = _make_order(ie_b)
        o_other = _make_order(other_ie)

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = {row["id"] for row in response.data}
        assert {o_retail.pk, o_ie_a.pk, o_ie_b.pk}.issubset(ids)
        assert o_other.pk not in ids

    def test_l1_does_not_see_sibling_node_orders(self) -> None:
        factory = FactoryNodeFactory()
        retail_a = RetailNetworkFactory(supplier=factory)
        retail_b = RetailNetworkFactory(supplier=factory)

        user = _make_employee(node=retail_a)

        _make_order(retail_a)
        sibling_order = _make_order(retail_b)

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = [row["id"] for row in response.data]
        assert sibling_order.pk not in ids


@pytest.mark.django_db
class TestOrderScopeOrphan:
    """Orphan-сотрудник (без узла): видит ВСЕ заказы."""

    def test_orphan_sees_all_orders(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie = IndividualEntrepreneurFactory(supplier=retail)

        user = _make_employee(node=None)

        o1 = _make_order(factory)
        o2 = _make_order(retail)
        o3 = _make_order(ie)

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = {row["id"] for row in response.data}
        assert {o1.pk, o2.pk, o3.pk}.issubset(ids)


@pytest.mark.django_db
class TestOrderScopeAdmin:
    """Admin/is_staff: видит ВСЕ заказы без ограничений."""

    def test_staff_sees_all_orders(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie = IndividualEntrepreneurFactory(supplier=retail)

        user = UserFactory(is_active=True, is_staff=True)

        o1 = _make_order(factory)
        o2 = _make_order(retail)
        o3 = _make_order(ie)

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = {row["id"] for row in response.data}
        assert {o1.pk, o2.pk, o3.pk}.issubset(ids)


# ---------------------------------------------------------------------------
# Inventory scope filtering — /api/v1/inventory/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestInventoryScopeL2:
    """L2-сотрудник: видит только остатки своего узла."""

    def test_l2_sees_only_own_node_inventory(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie_a = IndividualEntrepreneurFactory(supplier=retail)
        ie_b = IndividualEntrepreneurFactory(supplier=retail)

        user = _make_employee(node=ie_a)

        _make_inventory(ie_a)
        other = _make_inventory(ie_b)

        response = _client_for(user).get(INVENTORY_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = [row["id"] for row in response.data]
        assert len(ids) == 1
        assert other.pk not in ids

    def test_l2_does_not_see_parent_inventory(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie = IndividualEntrepreneurFactory(supplier=retail)

        user = _make_employee(node=ie)
        parent_inv = _make_inventory(retail)

        response = _client_for(user).get(INVENTORY_URL)

        ids = [row["id"] for row in response.data]
        assert parent_inv.pk not in ids


@pytest.mark.django_db
class TestInventoryScopeL1:
    """L1-сотрудник: видит остатки своего узла и дочерних."""

    def test_l1_sees_own_and_child_inventory(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie_a = IndividualEntrepreneurFactory(supplier=retail)
        ie_b = IndividualEntrepreneurFactory(supplier=retail)
        other_retail = RetailNetworkFactory(supplier=factory)
        other_ie = IndividualEntrepreneurFactory(supplier=other_retail)

        user = _make_employee(node=retail)

        inv_retail = _make_inventory(retail)
        inv_ie_a = _make_inventory(ie_a)
        inv_ie_b = _make_inventory(ie_b)
        inv_other = _make_inventory(other_ie)

        response = _client_for(user).get(INVENTORY_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = {row["id"] for row in response.data}
        assert {inv_retail.pk, inv_ie_a.pk, inv_ie_b.pk}.issubset(ids)
        assert inv_other.pk not in ids


@pytest.mark.django_db
class TestInventoryScopeOrphan:
    """Orphan-сотрудник: видит ВСЕ остатки."""

    def test_orphan_sees_all_inventory(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie = IndividualEntrepreneurFactory(supplier=retail)

        user = _make_employee(node=None)

        inv1 = _make_inventory(factory)
        inv2 = _make_inventory(retail)
        inv3 = _make_inventory(ie)

        response = _client_for(user).get(INVENTORY_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = {row["id"] for row in response.data}
        assert {inv1.pk, inv2.pk, inv3.pk}.issubset(ids)


# ---------------------------------------------------------------------------
# Return requests scope filtering — /api/v1/return-requests/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestReturnScopeL2:
    """L2-сотрудник: видит только возвраты своего узла."""

    def test_l2_sees_only_own_node_returns(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie_a = IndividualEntrepreneurFactory(supplier=retail)
        ie_b = IndividualEntrepreneurFactory(supplier=retail)

        user = _make_employee(node=ie_a)

        _make_return(ie_a)
        other = _make_return(ie_b)

        response = _client_for(user).get(RETURNS_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = [row["id"] for row in response.data]
        assert len(ids) == 1
        assert other.pk not in ids

    def test_l2_does_not_see_parent_returns(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie = IndividualEntrepreneurFactory(supplier=retail)

        user = _make_employee(node=ie)
        parent_ret = _make_return(retail)

        response = _client_for(user).get(RETURNS_URL)

        ids = [row["id"] for row in response.data]
        assert parent_ret.pk not in ids


@pytest.mark.django_db
class TestReturnScopeL1:
    """L1-сотрудник: видит возвраты своего узла и дочерних."""

    def test_l1_sees_own_and_child_returns(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie_a = IndividualEntrepreneurFactory(supplier=retail)
        ie_b = IndividualEntrepreneurFactory(supplier=retail)
        other_retail = RetailNetworkFactory(supplier=factory)
        other_ie = IndividualEntrepreneurFactory(supplier=other_retail)

        user = _make_employee(node=retail)

        ret_retail = _make_return(retail)
        ret_ie_a = _make_return(ie_a)
        ret_ie_b = _make_return(ie_b)
        ret_other = _make_return(other_ie)

        response = _client_for(user).get(RETURNS_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = {row["id"] for row in response.data}
        assert {ret_retail.pk, ret_ie_a.pk, ret_ie_b.pk}.issubset(ids)
        assert ret_other.pk not in ids

    def test_l1_does_not_see_sibling_returns(self) -> None:
        factory = FactoryNodeFactory()
        retail_a = RetailNetworkFactory(supplier=factory)
        retail_b = RetailNetworkFactory(supplier=factory)

        user = _make_employee(node=retail_a)

        _make_return(retail_a)
        sibling_ret = _make_return(retail_b)

        response = _client_for(user).get(RETURNS_URL)

        ids = [row["id"] for row in response.data]
        assert sibling_ret.pk not in ids


@pytest.mark.django_db
class TestReturnScopeOrphan:
    """Orphan-сотрудник: видит ВСЕ возвраты."""

    def test_orphan_sees_all_returns(self) -> None:
        factory = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory)
        ie = IndividualEntrepreneurFactory(supplier=retail)

        user = _make_employee(node=None)

        ret1 = _make_return(factory)
        ret2 = _make_return(retail)
        ret3 = _make_return(ie)

        response = _client_for(user).get(RETURNS_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = {row["id"] for row in response.data}
        assert {ret1.pk, ret2.pk, ret3.pk}.issubset(ids)


# ---------------------------------------------------------------------------
# Cross-endpoint: non-employee users (B2B, CUSTOMER) cannot access
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestNonEmployeeAccess:
    """Пользователи B2B и CUSTOMER не получают доступ к этим эндпоинтам."""

    def test_customer_gets_403_on_orders(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        response = _client_for(user).get(ORDERS_URL)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_customer_gets_403_on_inventory(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        response = _client_for(user).get(INVENTORY_URL)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_customer_gets_403_on_returns(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        response = _client_for(user).get(RETURNS_URL)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_anonymous_gets_401_on_orders(self) -> None:
        response = APIClient().get(ORDERS_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_anonymous_gets_401_on_inventory(self) -> None:
        response = APIClient().get(INVENTORY_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_anonymous_gets_401_on_returns(self) -> None:
        response = APIClient().get(RETURNS_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
