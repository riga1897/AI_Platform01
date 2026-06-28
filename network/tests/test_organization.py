"""
Тесты модели Organization и API /api/v1/organizations/.

Проверяют:
- Создание организации (модель)
- CRUD через API (сотрудники — полный доступ, B2B — только своя)
- Фильтрация queryset по роли
- Пермишены (анон, CUSTOMER, B2B, EMPLOYEE)
"""

from __future__ import annotations

import pytest
from django.db import IntegrityError
from rest_framework import status
from rest_framework.test import APIClient

from network.models import Organization, UserProfile
from network.tests.factories import OrganizationFactory, UserFactory

ORG_LIST_URL = "/api/v1/organizations/"


def _url_detail(pk: int) -> str:
    return f"/api/v1/organizations/{pk}/"


@pytest.mark.django_db
class TestOrganizationModel:
    """Тесты модели Organization."""

    def test_str_representation(self) -> None:
        """__str__ возвращает «Название (ИНН XXXXXXXXXX)»."""
        org = OrganizationFactory()
        assert "ИНН" in str(org)
        assert org.name in str(org)  # type: ignore[operator]

    def test_create_organization_minimal(self) -> None:
        """Создание организации с минимальными полями."""
        org = Organization.objects.create(
            name="ООО Тест",
            inn="1234567890",
            legal_address="Москва, ул. Ленина, 1",
            contact_person="Иванов И.И.",
            contact_email="ivanov@test.com",
        )
        assert org.pk is not None
        assert org.kpp == ""
        assert org.contact_phone == ""

    def test_inn_is_unique(self) -> None:
        """ИНН уникален."""
        OrganizationFactory(inn="9876543210")
        with pytest.raises(IntegrityError):
            OrganizationFactory(inn="9876543210")


@pytest.mark.django_db
class TestOrganizationApiEmployee:
    """API /api/v1/organizations/ для сотрудников (IsActiveEmployee)."""

    def setup_method(self) -> None:
        self.client = APIClient()
        self.employee = UserFactory(is_active=True, is_staff=True)
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]

    def test_employee_can_list_all_organizations(self) -> None:
        """Сотрудник видит все организации."""
        OrganizationFactory()
        OrganizationFactory(inn="1111111111")

        response = self.client.get(ORG_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2

    def test_employee_can_create_organization(self) -> None:
        """Сотрудник может создать организацию через API."""
        data = {
            "name": "ЗАО Новая",
            "inn": "5555555555",
            "kpp": "555555555",
            "legal_address": "СПб, ул. Мира, 5",
            "contact_person": "Петров П.П.",
            "contact_email": "petrov@org.com",
        }
        response = self.client.post(ORG_LIST_URL, data)
        assert response.status_code == status.HTTP_201_CREATED
        assert Organization.objects.filter(inn="5555555555").exists()

    def test_employee_can_update_organization(self) -> None:
        """Сотрудник может изменить организацию через PATCH."""
        org = OrganizationFactory()
        response = self.client.patch(_url_detail(org.pk), {"contact_phone": "+7-999-000-00-00"})  # type: ignore[attr-defined]
        assert response.status_code == status.HTTP_200_OK
        org.refresh_from_db()
        assert org.contact_phone == "+7-999-000-00-00"

    def test_employee_can_delete_organization(self) -> None:
        """Сотрудник может удалить организацию."""
        org = OrganizationFactory()
        response = self.client.delete(_url_detail(org.pk))  # type: ignore[attr-defined]
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Organization.objects.filter(pk=org.pk).exists()  # type: ignore[attr-defined]


@pytest.mark.django_db
class TestOrganizationApiB2B:
    """API /api/v1/organizations/ для B2B-клиентов."""

    def setup_method(self) -> None:
        self.client = APIClient()
        self.org = OrganizationFactory()
        self.b2b_user = UserFactory(is_active=True, is_staff=False)
        profile = self.b2b_user.profile
        profile.account_type = UserProfile.AccountType.B2B
        profile.organization = self.org
        profile.save()
        self.client.force_authenticate(user=self.b2b_user)  # type: ignore[arg-type]

    def test_b2b_can_retrieve_own_organization(self) -> None:
        """B2B-клиент может получить свою организацию."""
        response = self.client.get(_url_detail(self.org.pk))  # type: ignore[attr-defined]
        assert response.status_code == status.HTTP_200_OK
        assert response.data["inn"] == self.org.inn

    def test_b2b_cannot_see_other_organizations(self) -> None:
        """B2B-клиент не видит чужие организации в списке."""
        OrganizationFactory(inn="9999999999")

        response = self.client.get(ORG_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]["inn"] == self.org.inn

    def test_b2b_cannot_create_organization(self) -> None:
        """B2B-клиент не может создать организацию."""
        data = {
            "name": "Чужая ООО",
            "inn": "0000000001",
            "legal_address": "Москва",
            "contact_person": "Кто-то",
            "contact_email": "someone@test.com",
        }
        response = self.client.post(ORG_LIST_URL, data)
        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
class TestOrganizationQuerysetBranches:
    """Ветки get_queryset в OrganizationViewSet (строки 108 и 111)."""

    def test_employee_account_type_non_staff_sees_all(self) -> None:
        """EMPLOYEE account_type при is_staff=False возвращает все организации (строка 108)."""
        OrganizationFactory(inn="1111111110")
        OrganizationFactory(inn="1111111120")

        employee = UserFactory(is_active=True, is_staff=False)
        profile = employee.profile
        profile.account_type = UserProfile.AccountType.EMPLOYEE
        profile.save()

        client = APIClient()
        client.force_authenticate(user=employee)
        response = client.get(ORG_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2

    def test_b2b_without_organization_gets_empty_list(self) -> None:
        """B2B без organization_id возвращает пустой список (строка 111)."""
        OrganizationFactory(inn="2222222220")

        b2b = UserFactory(is_active=True, is_staff=False)
        profile = b2b.profile
        profile.account_type = UserProfile.AccountType.B2B
        profile.organization = None
        profile.save()

        client = APIClient()
        client.force_authenticate(user=b2b)
        response = client.get(ORG_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data == []


@pytest.mark.django_db
class TestOrganizationApiPermissions:
    """Пермишены: анон и CUSTOMER не имеют доступа."""

    def test_anonymous_cannot_access(self) -> None:
        """Анонимный пользователь → 401."""
        client = APIClient()
        response = client.get(ORG_LIST_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_customer_cannot_access(self) -> None:
        """CUSTOMER → 403 (IsEmployeeOrB2B блокирует)."""
        customer = UserFactory(is_active=True, is_staff=False)
        customer.profile.account_type = UserProfile.AccountType.CUSTOMER
        customer.profile.save()
        client = APIClient()
        client.force_authenticate(user=customer)  # type: ignore[arg-type]

        response = client.get(ORG_LIST_URL)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_customer_retrieve_also_denied(self) -> None:
        """CUSTOMER не может получить конкретную организацию → 403."""
        org = OrganizationFactory(inn="7777777777")
        customer = UserFactory(is_active=True, is_staff=False)
        customer.profile.account_type = UserProfile.AccountType.CUSTOMER
        customer.profile.save()
        client = APIClient()
        client.force_authenticate(user=customer)  # type: ignore[arg-type]

        response = client.get(_url_detail(org.pk))

        assert response.status_code == status.HTTP_403_FORBIDDEN
