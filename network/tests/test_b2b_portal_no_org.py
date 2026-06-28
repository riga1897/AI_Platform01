"""
Тесты B2B-портала для пользователей с неактивной или отсутствующей организацией.

Покрывают следующие edge-cases:
- B2BDashboardView (GET /api/v1/b2b/dashboard/)
- SupplierRecommendationView (GET /api/v1/b2b/supplier-recommendation/)
- RFQViewSet list (GET /api/v1/rfq/)
- RFQViewSet create (POST /api/v1/rfq/)

Для каждого эндпоинта проверяем два сценария:
1. B2B-пользователь без организации (profile.organization is None)
2. B2B-пользователь с неактивной организацией (org.is_active = False)

Цель: убедиться, что сервер не возвращает 500, и что ответы содержат
структурированные данные onboarding-подсказки (code, next_steps, contact_admin)
там, где это задокументировано.
"""

from __future__ import annotations

from datetime import date

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import Organization, Product, UserProfile
from network.tests.factories import (
    FactoryNodeFactory,
    OrganizationFactory,
    ProductFactory,
    UserFactory,
)

API_V1 = "/api/v1"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_b2b_user(organization: Organization | None = None) -> User:
    """Создаёт B2B-пользователя (опционально привязанного к организации)."""
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile  # type: ignore[assignment]
    profile.account_type = UserProfile.AccountType.B2B
    profile.organization = organization
    profile.save()
    return user


def _make_customer_user() -> User:
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile  # type: ignore[assignment]
    profile.account_type = UserProfile.AccountType.CUSTOMER
    profile.save()
    return user


# ---------------------------------------------------------------------------
# B2BDashboardView
# ---------------------------------------------------------------------------


class TestB2BDashboardViewNoOrg(APITestCase):
    """GET /api/v1/b2b/dashboard/ — B2B-пользователь без организации.

    Ожидаемое поведение: 403 со структурированным onboarding-ответом.
    """

    def setUp(self) -> None:
        self.url = f"{API_V1}/b2b/dashboard/"
        self.user = _make_b2b_user(organization=None)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_b2b_no_org_returns_403_not_500(self) -> None:
        """B2B без организации → 403 (не 500)."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_b2b_no_org_response_has_detail(self) -> None:
        """Ответ 403 содержит описание проблемы (не пустое тело)."""
        response = self.client.get(self.url)
        self.assertIn("detail", response.data)  # type: ignore[arg-type]

    def test_b2b_no_org_detail_mentions_organization(self) -> None:
        """Сообщение об ошибке указывает на причину (организация)."""
        response = self.client.get(self.url)
        detail = response.data.get("detail", "")  # type: ignore[union-attr]
        self.assertIn("организаци", detail.lower())

    def test_b2b_no_org_response_has_code_no_organization(self) -> None:
        """Структурированный 403: поле code='no_organization' для фронтенда."""
        response = self.client.get(self.url)
        self.assertEqual(response.data.get("code"), "no_organization")  # type: ignore[union-attr]

    def test_b2b_no_org_response_has_next_steps(self) -> None:
        """Структурированный 403: поле next_steps с actionable-подсказкой."""
        response = self.client.get(self.url)
        next_steps = response.data.get("next_steps", "")  # type: ignore[union-attr]
        self.assertTrue(len(next_steps) > 0, "next_steps should not be empty")

    def test_b2b_no_org_response_has_contact_admin_true(self) -> None:
        """Структурированный 403: contact_admin=True."""
        response = self.client.get(self.url)
        self.assertIs(response.data.get("contact_admin"), True)  # type: ignore[union-attr]

    def test_unauthenticated_returns_401_not_500(self) -> None:
        """Анонимный доступ → 401 (JWT-protected endpoint), без 500."""
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_user_gets_403_without_no_org_code(self) -> None:
        """CUSTOMER user gets a plain 403 — no code='no_organization'."""
        customer = _make_customer_user()
        self.client.force_authenticate(user=customer)  # type: ignore[arg-type]
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertNotEqual(response.data.get("code"), "no_organization")  # type: ignore[union-attr]


class TestB2BDashboardViewInactiveOrg(APITestCase):
    """GET /api/v1/b2b/dashboard/ — B2B-пользователь с неактивной организацией.

    Вью проверяет наличие организации И её статус is_active.
    Поэтому ожидается 403 (пользователь не допускается к дашборду).
    """

    def setUp(self) -> None:
        self.url = f"{API_V1}/b2b/dashboard/"
        self.inactive_org = OrganizationFactory(is_active=False)
        self.user = _make_b2b_user(organization=self.inactive_org)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_b2b_inactive_org_returns_403_not_500(self) -> None:
        """B2B с неактивной организацией → 403 (вью проверяет org.is_active)."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_b2b_inactive_org_response_has_detail(self) -> None:
        """Ответ 403 содержит описание проблемы."""
        response = self.client.get(self.url)
        self.assertIn("detail", response.data)  # type: ignore[arg-type]

    def test_b2b_inactive_org_detail_mentions_organization(self) -> None:
        """Сообщение об ошибке указывает на причину (организация)."""
        response = self.client.get(self.url)
        detail = response.data.get("detail", "")  # type: ignore[union-attr]
        self.assertIn("организаци", detail.lower())


# ---------------------------------------------------------------------------
# RFQViewSet — list
# ---------------------------------------------------------------------------


class TestRFQListNoOrg(APITestCase):
    """GET /api/v1/rfq/ — B2B-пользователь без организации.

    Ожидаемое поведение: 403 со структурированным onboarding-ответом
    (code='no_organization', next_steps, contact_admin).
    """

    def setUp(self) -> None:
        self.url = f"{API_V1}/rfq/"
        self.user = _make_b2b_user(organization=None)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_b2b_no_org_rfq_list_returns_403_not_500(self) -> None:
        """B2B без организации → GET /rfq/ возвращает 403 без 500."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_b2b_no_org_rfq_list_has_code_no_organization(self) -> None:
        """Структурированный 403: поле code='no_organization' для фронтенда."""
        response = self.client.get(self.url)
        self.assertEqual(response.data.get("code"), "no_organization")  # type: ignore[union-attr]

    def test_b2b_no_org_rfq_list_has_next_steps(self) -> None:
        """Структурированный 403: поле next_steps с actionable-подсказкой."""
        response = self.client.get(self.url)
        next_steps = response.data.get("next_steps", "")  # type: ignore[union-attr]
        self.assertTrue(len(next_steps) > 0, "next_steps should not be empty")

    def test_b2b_no_org_rfq_list_has_contact_admin_true(self) -> None:
        """Структурированный 403: contact_admin=True."""
        response = self.client.get(self.url)
        self.assertIs(response.data.get("contact_admin"), True)  # type: ignore[union-attr]

    def test_b2b_no_org_rfq_list_has_detail(self) -> None:
        """Структурированный 403: поле detail присутствует."""
        response = self.client.get(self.url)
        self.assertIn("detail", response.data)  # type: ignore[arg-type]


class TestRFQListInactiveOrg(APITestCase):
    """GET /api/v1/rfq/ — B2B-пользователь с неактивной организацией.

    Ожидаемое поведение: 200, пустой список (нет RFQ), без 500.
    """

    def setUp(self) -> None:
        self.url = f"{API_V1}/rfq/"
        self.inactive_org = OrganizationFactory(is_active=False)
        self.user = _make_b2b_user(organization=self.inactive_org)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_b2b_inactive_org_rfq_list_returns_200_not_500(self) -> None:
        """B2B с неактивной организацией → GET /rfq/ возвращает 200 без 500."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_b2b_inactive_org_rfq_list_is_empty_when_no_rfqs(self) -> None:
        """B2B с неактивной организацией → список RFQ пустой (если нет заявок)."""
        response = self.client.get(self.url)
        self.assertEqual(len(response.data), 0)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# RFQViewSet — create
# ---------------------------------------------------------------------------


class TestRFQCreateNoOrg(APITestCase):
    """POST /api/v1/rfq/ — B2B-пользователь без организации.

    Ожидаемое поведение: 400 с сообщением об ошибке (без 500).

    Два сценария:
    1. Payload без buyer_org — сериализатор сам возвращает 400 (required field).
    2. Payload с buyer_org (любой организацией) — perform_create выявляет,
       что profile.organization is None, и возвращает 400 с явным сообщением.
    """

    def setUp(self) -> None:
        self.url = f"{API_V1}/rfq/"
        self.node = FactoryNodeFactory()
        self.product: Product = ProductFactory(network_node=self.node, release_date=date(2024, 1, 15))  # type: ignore[assignment]
        self.product.stock = 10
        self.product.save(update_fields=["stock"])
        self.user = _make_b2b_user(organization=None)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        self.dummy_org = OrganizationFactory(is_active=True)

    def _payload_without_buyer_org(self) -> dict:
        return {
            "supplier_node": self.node.pk,
            "status": "DRAFT",
            "items": [
                {"product": self.product.pk, "quantity": 5, "unit_price": "1000.00"},
            ],
        }

    def _payload_with_buyer_org(self) -> dict:
        return {
            "supplier_node": self.node.pk,
            "buyer_org": self.dummy_org.pk,
            "status": "DRAFT",
            "items": [
                {"product": self.product.pk, "quantity": 5, "unit_price": "1000.00"},
            ],
        }

    def test_b2b_no_org_rfq_create_without_buyer_org_returns_400_not_500(self) -> None:
        """B2B без организации, payload без buyer_org → 400 (сериализатор: required), без 500."""
        response = self.client.post(self.url, self._payload_without_buyer_org(), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_b2b_no_org_rfq_create_without_buyer_org_error_has_buyer_org_key(self) -> None:
        """Ошибка 400 содержит ключ buyer_org (поле сериализатора)."""
        response = self.client.post(self.url, self._payload_without_buyer_org(), format="json")
        self.assertIn("buyer_org", response.data)  # type: ignore[arg-type]

    def test_b2b_no_org_rfq_create_with_buyer_org_returns_400_not_500(self) -> None:
        """B2B без организации, payload с buyer_org → perform_create возвращает 400, без 500."""
        response = self.client.post(self.url, self._payload_with_buyer_org(), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_b2b_no_org_rfq_create_with_buyer_org_error_mentions_org(self) -> None:
        """perform_create: ошибка содержит упоминание организации."""
        response = self.client.post(self.url, self._payload_with_buyer_org(), format="json")
        error_text = str(response.data)
        self.assertIn("организаци", error_text.lower())


# ---------------------------------------------------------------------------
# SupplierRecommendationView
# ---------------------------------------------------------------------------


class TestSupplierRecommendationNoOrg(APITestCase):
    """GET /api/v1/b2b/supplier-recommendation/ — B2B-пользователь без организации.

    SupplierRecommendationView использует IsEmployeeOrB2B, которая пропускает B2B
    независимо от организации. Сам вью обрабатывает org=None корректно.
    """

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.product: Product = ProductFactory(network_node=self.node, release_date=date(2024, 1, 15))  # type: ignore[assignment]
        self.product.stock = 5
        self.product.save(update_fields=["stock"])
        self.url = f"{API_V1}/b2b/supplier-recommendation/"
        self.user = _make_b2b_user(organization=None)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_b2b_no_org_recommendation_without_product_id_returns_400(self) -> None:
        """Запрос без product_id → 400 (не 500)."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_b2b_no_org_recommendation_with_valid_product_returns_200(self) -> None:
        """B2B без организации + существующий product_id → 200, без 500."""
        response = self.client.get(self.url, {"product_id": self.product.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_b2b_no_org_recommendation_response_has_recommended_supplier_key(self) -> None:
        """Ответ содержит ключ recommended_supplier (может быть None)."""
        response = self.client.get(self.url, {"product_id": self.product.pk})
        self.assertIn("recommended_supplier", response.data)  # type: ignore[arg-type]

    def test_b2b_no_org_recommendation_invalid_product_returns_404(self) -> None:
        """Несуществующий product_id → 404, без 500."""
        response = self.client.get(self.url, {"product_id": 999999})
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class TestSupplierRecommendationInactiveOrg(APITestCase):
    """GET /api/v1/b2b/supplier-recommendation/ — B2B-пользователь с неактивной организацией.

    Вью пропускает B2B независимо от статуса организации (IsEmployeeOrB2B).
    """

    def setUp(self) -> None:
        self.node = FactoryNodeFactory()
        self.product: Product = ProductFactory(network_node=self.node, release_date=date(2024, 1, 15))  # type: ignore[assignment]
        self.product.stock = 5
        self.product.save(update_fields=["stock"])
        self.url = f"{API_V1}/b2b/supplier-recommendation/"
        self.inactive_org = OrganizationFactory(is_active=False)
        self.user = _make_b2b_user(organization=self.inactive_org)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_b2b_inactive_org_recommendation_with_valid_product_returns_200(self) -> None:
        """B2B с неактивной организацией + валидный product_id → 200, без 500."""
        response = self.client.get(self.url, {"product_id": self.product.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_b2b_inactive_org_recommendation_response_has_key(self) -> None:
        """Ответ содержит ключ recommended_supplier."""
        response = self.client.get(self.url, {"product_id": self.product.pk})
        self.assertIn("recommended_supplier", response.data)  # type: ignore[arg-type]

    def test_b2b_inactive_org_recommendation_without_product_id_returns_400(self) -> None:
        """Запрос без product_id → 400 (не 500)."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


# ---------------------------------------------------------------------------
# RFQViewSet — create for inactive org
# ---------------------------------------------------------------------------


class TestRFQCreateInactiveOrg(APITestCase):
    """POST /api/v1/rfq/ — B2B-пользователь с неактивной организацией.

    IsEmployeeOrB2B пропускает B2B независимо от статуса организации.
    perform_create видит profile.organization (не None), поэтому сохраняет RFQ.
    Ожидаемое поведение: 201 (создание прошло успешно), без 500.
    """

    def setUp(self) -> None:
        self.url = f"{API_V1}/rfq/"
        self.node = FactoryNodeFactory()
        self.product: Product = ProductFactory(network_node=self.node, release_date=date(2024, 1, 15))  # type: ignore[assignment]
        self.product.stock = 10
        self.product.save(update_fields=["stock"])
        self.inactive_org = OrganizationFactory(is_active=False)
        self.user = _make_b2b_user(organization=self.inactive_org)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def _payload(self) -> dict:
        return {
            "supplier_node": self.node.pk,
            "buyer_org": self.inactive_org.pk,
            "status": "DRAFT",
            "items": [
                {"product": self.product.pk, "quantity": 3, "unit_price": "500.00"},
            ],
        }

    def test_b2b_inactive_org_rfq_create_returns_201_not_500(self) -> None:
        """B2B с неактивной организацией → POST /rfq/ возвращает 201, без 500.

        Вью не проверяет org.is_active при создании RFQ.
        """
        response = self.client.post(self.url, self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_b2b_inactive_org_rfq_create_buyer_org_is_users_own_org(self) -> None:
        """perform_create принудительно устанавливает buyer_org из профиля пользователя."""
        response = self.client.post(self.url, self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["buyer_org"], self.inactive_org.pk)  # type: ignore[index]
