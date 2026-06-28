"""
Тесты B2B-ценообразования и рекомендации поставщика.

Покрывают:
- get_b2b_price(): корректность скидок по уровням
- recommend_supplier(): выбор ближайшего узла с остатком
- GET /api/v1/b2b/dashboard/: сводный дашборд для B2B-пользователя
- GET /api/v1/b2b/supplier-recommendation/?product_id=<id>
- b2b_price в ProductSerializer (контекстное поле)
- accept/reject shortcuts в RFQViewSet
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import (
    Inventory,
    NetworkNode,
    Organization,
    Product,
    RFQ,
    UserProfile,
)
from network.services.b2b_pricing import get_b2b_price, recommend_supplier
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


def _make_org(price_tier: str = Organization.PriceTier.RETAIL) -> Organization:
    org = OrganizationFactory()
    org.price_tier = price_tier
    org.save(update_fields=["price_tier"])
    return org


def _make_b2b_user(organization: Organization | None = None) -> User:
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.B2B
    profile.organization = organization
    profile.save()
    return user


def _make_employee_user(node: NetworkNode) -> User:
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.EMPLOYEE
    profile.node = node
    profile.save()
    return user


def _make_product(node: NetworkNode, price: str = "10000.00", stock: int = 10) -> Product:
    product = ProductFactory(network_node=node, release_date=date(2024, 1, 15))
    product.price = Decimal(price)
    product.stock = stock
    product.save(update_fields=["price", "stock"])
    return product


def _add_inventory(node: NetworkNode, product: Product, qty: int) -> Inventory:
    inv, _ = Inventory.objects.get_or_create(node=node, product=product, defaults={"quantity": qty})
    if inv.quantity != qty:
        inv.quantity = qty
        inv.save(update_fields=["quantity"])
    return inv


# ---------------------------------------------------------------------------
# Unit tests: get_b2b_price
# ---------------------------------------------------------------------------


class TestGetB2BPrice(APITestCase):
    """Unit-тесты функции get_b2b_price()."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.product = _make_product(self.node, price="10000.00")

    def _org(self, tier: str) -> Organization:
        return _make_org(price_tier=tier)

    def test_retail_tier_no_discount(self) -> None:
        """RETAIL — без скидки, розничная цена."""
        org = self._org(Organization.PriceTier.RETAIL)
        self.assertEqual(get_b2b_price(self.product, org), Decimal("10000.00"))

    def test_bronze_tier_5_percent_discount(self) -> None:
        """BRONZE — скидка 5%."""
        org = self._org(Organization.PriceTier.BRONZE)
        self.assertEqual(get_b2b_price(self.product, org), Decimal("9500.00"))

    def test_silver_tier_10_percent_discount(self) -> None:
        """SILVER — скидка 10%."""
        org = self._org(Organization.PriceTier.SILVER)
        self.assertEqual(get_b2b_price(self.product, org), Decimal("9000.00"))

    def test_gold_tier_15_percent_discount(self) -> None:
        """GOLD — скидка 15%."""
        org = self._org(Organization.PriceTier.GOLD)
        self.assertEqual(get_b2b_price(self.product, org), Decimal("8500.00"))

    def test_unknown_tier_treated_as_retail(self) -> None:
        """Неизвестный tier → нулевая скидка."""
        org = self._org(Organization.PriceTier.RETAIL)
        org.price_tier = "UNKNOWN"
        self.assertEqual(get_b2b_price(self.product, org), Decimal("10000.00"))

    def test_result_rounded_to_2_decimals(self) -> None:
        """Результат всегда округлён до 2 знаков."""
        self.product.price = Decimal("33.33")
        self.product.save(update_fields=["price"])
        org = self._org(Organization.PriceTier.SILVER)
        result = get_b2b_price(self.product, org)
        self.assertEqual(result, Decimal("30.00"))

    def test_default_tier_is_retail(self) -> None:
        """По умолчанию организация имеет RETAIL-уровень."""
        org = OrganizationFactory()
        self.assertEqual(org.price_tier, Organization.PriceTier.RETAIL)


# ---------------------------------------------------------------------------
# Unit tests: recommend_supplier
# ---------------------------------------------------------------------------


class TestRecommendSupplier(APITestCase):
    """Unit-тесты функции recommend_supplier()."""

    def setUp(self) -> None:
        self.factory_node = FactoryNodeFactory()
        self.retail_node = RetailNetworkFactory(supplier=self.factory_node)
        self.ie_node = IndividualEntrepreneurFactory(supplier=self.retail_node)
        self.product = _make_product(self.factory_node, stock=0)
        self.org = _make_org()

    def test_returns_none_when_no_inventory(self) -> None:
        """Нет Inventory-записей → None."""
        result = recommend_supplier(self.product, self.org)
        self.assertIsNone(result)

    def test_returns_only_available_node(self) -> None:
        """Единственный узел с остатком → рекомендуется он."""
        _add_inventory(self.factory_node, self.product, 50)
        result = recommend_supplier(self.product, self.org)
        self.assertEqual(result, self.factory_node)

    def test_prefers_lower_hierarchy_level(self) -> None:
        """Узел с меньшим hierarchy_level имеет приоритет."""
        _add_inventory(self.factory_node, self.product, 10)
        _add_inventory(self.retail_node, self.product, 100)
        result = recommend_supplier(self.product, self.org)
        self.assertEqual(result, self.factory_node)

    def test_prefers_higher_quantity_when_same_level(self) -> None:
        """При одинаковом уровне — выбирается узел с бОльшим остатком."""
        factory2 = FactoryNodeFactory()
        p2 = _make_product(factory2, stock=0)
        p2.pk = self.product.pk
        _add_inventory(self.factory_node, self.product, 5)
        factory_alt = FactoryNodeFactory()
        _add_inventory(factory_alt, self.product, 200)
        result = recommend_supplier(self.product, self.org)
        self.assertEqual(result, factory_alt)

    def test_zero_quantity_nodes_excluded(self) -> None:
        """Узлы с quantity=0 не рекомендуются."""
        _add_inventory(self.factory_node, self.product, 0)
        _add_inventory(self.retail_node, self.product, 30)
        result = recommend_supplier(self.product, self.org)
        self.assertEqual(result, self.retail_node)


# ---------------------------------------------------------------------------
# Integration: b2b_price in supplier catalog
# ---------------------------------------------------------------------------


class TestB2BPriceInCatalog(APITestCase):
    """b2b_price в ответе catalog — только для B2B-пользователей."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.product = _make_product(self.node, price="10000.00", stock=5)
        self.org = _make_org(Organization.PriceTier.GOLD)
        self.b2b_user = _make_b2b_user(self.org)

    def test_b2b_price_visible_to_b2b_user(self) -> None:
        """B2B-пользователь видит b2b_price в каталоге."""
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/supplier-catalog/{self.product.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("b2b_price", response.data)
        self.assertEqual(response.data["b2b_price"], "8500.00")

    def test_b2b_price_absent_for_anonymous(self) -> None:
        """Анонимный пользователь не видит поле b2b_price (поле полностью отсутствует)."""
        response = self.client.get(f"{API_V1}/supplier-catalog/{self.product.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("b2b_price", response.data)

    def test_b2b_price_absent_for_customer(self) -> None:
        """CUSTOMER не видит поле b2b_price (поле полностью отсутствует)."""
        customer = UserFactory(is_active=True, is_staff=False)
        profile = customer.profile
        profile.account_type = UserProfile.AccountType.CUSTOMER
        profile.save()
        self.client.force_authenticate(user=customer)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/supplier-catalog/{self.product.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("b2b_price", response.data)

    def test_b2b_price_absent_for_b2b_without_org(self) -> None:
        """B2B без организации — поле b2b_price отсутствует в ответе."""
        user = _make_b2b_user(None)
        self.client.force_authenticate(user=user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/supplier-catalog/{self.product.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("b2b_price", response.data)

    def test_b2b_price_bronze_5_percent(self) -> None:
        """BRONZE: скидка 5% отображается корректно."""
        org_bronze = _make_org(Organization.PriceTier.BRONZE)
        user = _make_b2b_user(org_bronze)
        self.client.force_authenticate(user=user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/supplier-catalog/{self.product.pk}/")
        self.assertEqual(response.data["b2b_price"], "9500.00")


# ---------------------------------------------------------------------------
# Integration: B2B Dashboard
# ---------------------------------------------------------------------------


class TestB2BDashboard(APITestCase):
    """Тесты GET /api/v1/b2b/dashboard/."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.org = _make_org(Organization.PriceTier.SILVER)
        self.b2b_user = _make_b2b_user(self.org)
        self.product = _make_product(self.node, price="10000.00", stock=5)

    def _create_rfq(self, rfq_status: str = RFQ.Status.SUBMITTED) -> RFQ:
        rfq = RFQ.objects.create(
            supplier_node=self.node,
            buyer_org=self.org,
            buyer_user=self.b2b_user,
            status=rfq_status,
        )
        from network.models import RFQItem
        RFQItem.objects.create(rfq=rfq, product=self.product, quantity=10, unit_price=Decimal("9000.00"))
        return rfq

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_returns_403(self) -> None:
        customer = UserFactory(is_active=True, is_staff=False)
        profile = customer.profile
        profile.account_type = UserProfile.AccountType.CUSTOMER
        profile.save()
        self.client.force_authenticate(user=customer)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_b2b_without_org_returns_403(self) -> None:
        user = _make_b2b_user(None)
        self.client.force_authenticate(user=user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_dashboard_returns_200_for_b2b(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_dashboard_contains_expected_fields(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        for field in ("organization", "rfqs_summary", "savings_total", "recent_rfqs"):
            self.assertIn(field, response.data)

    def test_price_tier_in_organization_block(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        org_data = response.data["organization"]
        self.assertEqual(org_data["price_tier"], Organization.PriceTier.SILVER)

    def test_rfqs_summary_counts(self) -> None:
        self._create_rfq(RFQ.Status.SUBMITTED)
        self._create_rfq(RFQ.Status.ACCEPTED)
        self._create_rfq(RFQ.Status.REJECTED)
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        summary = response.data["rfqs_summary"]
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["pending"], 1)
        self.assertEqual(summary["accepted"], 1)
        self.assertEqual(summary["rejected"], 1)

    def test_savings_total_computed_correctly(self) -> None:
        """SILVER (−10%) × 10 шт. по цене 10000 = экономия 1000 × 10 = 10000."""
        self._create_rfq(RFQ.Status.ACCEPTED)
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        self.assertEqual(Decimal(response.data["savings_total"]), Decimal("10000.00"))

    def test_savings_zero_when_no_accepted_rfqs(self) -> None:
        self._create_rfq(RFQ.Status.SUBMITTED)
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        self.assertEqual(Decimal(response.data["savings_total"]), Decimal("0.00"))

    def test_recent_rfqs_has_expected_fields(self) -> None:
        self._create_rfq()
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        self.assertGreater(len(response.data["recent_rfqs"]), 0)
        rfq = response.data["recent_rfqs"][0]
        for field in ("id", "supplier_node", "supplier_node_name", "status", "status_display", "items_count"):
            self.assertIn(field, rfq)

    def test_recent_rfqs_capped_at_5(self) -> None:
        for _ in range(7):
            self._create_rfq()
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/dashboard/")
        self.assertLessEqual(len(response.data["recent_rfqs"]), 5)


# ---------------------------------------------------------------------------
# Integration: Supplier Recommendation endpoint
# ---------------------------------------------------------------------------


class TestSupplierRecommendationEndpoint(APITestCase):
    """Тесты GET /api/v1/b2b/supplier-recommendation/."""

    def setUp(self) -> None:
        self.factory_node = FactoryNodeFactory()
        self.product = _make_product(self.factory_node, stock=0)
        self.org = _make_org()
        self.b2b_user = _make_b2b_user(self.org)

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.get(f"{API_V1}/b2b/supplier-recommendation/?product_id={self.product.pk}")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_missing_product_id_returns_400(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/supplier-recommendation/")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_product_id_returns_404(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/supplier-recommendation/?product_id=99999")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_no_stock_returns_null_supplier(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/supplier-recommendation/?product_id={self.product.pk}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["recommended_supplier"])

    def test_returns_node_with_stock(self) -> None:
        _add_inventory(self.factory_node, self.product, 50)
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/supplier-recommendation/?product_id={self.product.pk}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        supplier = response.data["recommended_supplier"]
        self.assertIsNotNone(supplier)
        self.assertEqual(supplier["id"], self.factory_node.pk)
        self.assertEqual(supplier["quantity_available"], 50)
        self.assertIn("explanation", supplier)

    def test_response_has_node_fields(self) -> None:
        _add_inventory(self.factory_node, self.product, 10)
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/b2b/supplier-recommendation/?product_id={self.product.pk}")
        supplier = response.data["recommended_supplier"]
        for field in ("id", "name", "node_type", "node_type_display", "hierarchy_level", "city", "country",
                      "quantity_available", "explanation"):
            self.assertIn(field, supplier)


# ---------------------------------------------------------------------------
# Integration: accept/reject shortcuts
# ---------------------------------------------------------------------------


class TestRFQAcceptRejectShortcuts(APITestCase):
    """Тесты POST /rfq/{id}/accept/ и /rfq/{id}/reject/."""

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.org = _make_org()
        self.b2b_user = _make_b2b_user(self.org)
        self.employee_user = _make_employee_user(self.node)
        self.admin_user = UserFactory(is_active=True, is_staff=True)
        self.rfq = RFQ.objects.create(
            supplier_node=self.node,
            buyer_org=self.org,
            buyer_user=self.b2b_user,
            status=RFQ.Status.SUBMITTED,
        )

    def test_employee_can_accept_submitted_rfq(self) -> None:
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/accept/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.rfq.refresh_from_db()
        self.assertEqual(self.rfq.status, RFQ.Status.ACCEPTED)

    def test_employee_can_reject_submitted_rfq(self) -> None:
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/reject/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.rfq.refresh_from_db()
        self.assertEqual(self.rfq.status, RFQ.Status.REJECTED)

    def test_admin_can_accept_submitted_rfq(self) -> None:
        self.client.force_authenticate(user=self.admin_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/accept/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.rfq.refresh_from_db()
        self.assertEqual(self.rfq.status, RFQ.Status.ACCEPTED)

    def test_admin_can_reject_submitted_rfq(self) -> None:
        self.client.force_authenticate(user=self.admin_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/reject/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.rfq.refresh_from_db()
        self.assertEqual(self.rfq.status, RFQ.Status.REJECTED)

    def test_buyer_cannot_accept_rfq(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/accept/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_buyer_cannot_reject_rfq(self) -> None:
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/reject/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cannot_accept_already_accepted_rfq(self) -> None:
        self.rfq.status = RFQ.Status.ACCEPTED
        self.rfq.save(update_fields=["status"])
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/accept/")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_reject_already_rejected_rfq(self) -> None:
        self.rfq.status = RFQ.Status.REJECTED
        self.rfq.save(update_fields=["status"])
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/reject/")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_accept_draft_rfq(self) -> None:
        self.rfq.status = RFQ.Status.DRAFT
        self.rfq.save(update_fields=["status"])
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/accept/")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/accept/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_accept_returns_rfq_data(self) -> None:
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/accept/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.rfq.pk)
        self.assertEqual(response.data["status"], RFQ.Status.ACCEPTED)

    def test_reject_returns_rfq_data(self) -> None:
        self.client.force_authenticate(user=self.employee_user)  # type: ignore[arg-type]
        response = self.client.post(f"{API_V1}/rfq/{self.rfq.pk}/reject/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.rfq.pk)
        self.assertEqual(response.data["status"], RFQ.Status.REJECTED)
