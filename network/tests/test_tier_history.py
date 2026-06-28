"""
Тесты для истории изменений ценового тира B2B-организаций.

GET  /api/v1/b2b/clients/<org_id>/tier-history/  — журнал изменений тира
PATCH /api/v1/b2b/clients/<org_id>/set-tier/     — создаёт запись в журнале

Проверяют:
- Доступ EMPLOYEE/ADMIN (200), B2B → 403, CUSTOMER → 403, anon → 401
- PATCH set-tier создаёт запись в PriceTierChangeLog
- Запись содержит: old_tier, new_tier, changed_by, changed_at
- История возвращается в порядке убывания даты (новые сначала)
- При отсутствии истории возвращается пустой results []
- 404 при несуществующей организации
- Несколько смен тира — несколько записей
"""

from __future__ import annotations

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from network.models import Organization, PriceTierChangeLog, UserProfile
from network.tests.factories import OrganizationFactory, UserFactory


def _tier_history_url(org_id: int) -> str:
    return f"/api/v1/b2b/clients/{org_id}/tier-history/"


def _set_tier_url(org_id: int) -> str:
    return f"/api/v1/b2b/clients/{org_id}/set-tier/"


def make_employee(is_staff: bool = False):
    user = UserFactory(is_active=True, is_staff=is_staff)
    if not is_staff:
        profile = user.profile
        profile.account_type = UserProfile.AccountType.EMPLOYEE
        profile.save()
    return user


def make_b2b(org: Organization):
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.B2B
    profile.organization = org
    profile.save()
    return user


def make_customer():
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.CUSTOMER
    profile.save()
    return user


@pytest.mark.django_db
class TestTierHistoryPermissions:
    """Проверка прав доступа к GET /api/v1/b2b/clients/<id>/tier-history/."""

    def setup_method(self) -> None:
        self.org = OrganizationFactory()

    def test_anonymous_gets_401(self) -> None:
        client = APIClient()
        response = client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_customer_gets_403(self) -> None:
        user = make_customer()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_b2b_user_gets_403(self) -> None:
        user = make_b2b(self.org)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_employee_gets_200(self) -> None:
        user = make_employee()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK

    def test_admin_staff_gets_200(self) -> None:
        user = make_employee(is_staff=True)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK

    def test_nonexistent_org_returns_404(self) -> None:
        user = make_employee()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_tier_history_url(99999))
        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestTierHistoryData:
    """Проверка данных истории изменений тира."""

    def setup_method(self) -> None:
        self.client = APIClient()
        self.employee = make_employee()
        self.client.force_authenticate(user=self.employee)
        self.org = OrganizationFactory()

    def test_empty_history_returns_empty_results(self) -> None:
        response = self.client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 0
        assert response.data["results"] == []

    def test_history_contains_required_fields(self) -> None:
        response = self.client.get(_tier_history_url(self.org.pk))
        assert "organization_id" in response.data
        assert "organization_name" in response.data
        assert "count" in response.data
        assert "results" in response.data

    def test_set_tier_creates_log_entry(self) -> None:
        self.org.price_tier = Organization.PriceTier.RETAIL
        self.org.save()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")

        assert PriceTierChangeLog.objects.filter(organization=self.org).count() == 1

    def test_log_entry_records_old_and_new_tier(self) -> None:
        self.org.price_tier = Organization.PriceTier.RETAIL
        self.org.save()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "SILVER"}, format="json")

        log = PriceTierChangeLog.objects.get(organization=self.org)
        assert log.old_tier == Organization.PriceTier.RETAIL
        assert log.new_tier == Organization.PriceTier.SILVER

    def test_log_entry_records_changed_by(self) -> None:
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "BRONZE"}, format="json")

        log = PriceTierChangeLog.objects.get(organization=self.org)
        assert log.changed_by == self.employee

    def test_history_endpoint_returns_log_entry(self) -> None:
        self.org.price_tier = Organization.PriceTier.RETAIL
        self.org.save()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")

        response = self.client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 1
        entry = response.data["results"][0]
        assert entry["old_tier"] == "RETAIL"
        assert entry["new_tier"] == "GOLD"
        assert "changed_by" in entry
        assert "changed_at" in entry

    def test_history_entry_contains_display_values(self) -> None:
        self.org.price_tier = Organization.PriceTier.RETAIL
        self.org.save()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "BRONZE"}, format="json")

        response = self.client.get(_tier_history_url(self.org.pk))
        entry = response.data["results"][0]
        assert "old_tier_display" in entry
        assert "new_tier_display" in entry

    def test_history_ordered_newest_first(self) -> None:
        self.org.price_tier = Organization.PriceTier.RETAIL
        self.org.save()

        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "BRONZE"}, format="json")
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "SILVER"}, format="json")
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")

        response = self.client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK
        results = response.data["results"]
        assert len(results) == 3
        assert results[0]["new_tier"] == "GOLD"
        assert results[1]["new_tier"] == "SILVER"
        assert results[2]["new_tier"] == "BRONZE"

    def test_multiple_tier_changes_all_logged(self) -> None:
        self.org.price_tier = Organization.PriceTier.RETAIL
        self.org.save()

        for tier in ["BRONZE", "SILVER", "GOLD", "RETAIL"]:
            self.client.patch(_set_tier_url(self.org.pk), {"price_tier": tier}, format="json")

        assert PriceTierChangeLog.objects.filter(organization=self.org).count() == 4

    def test_history_isolated_per_organization(self) -> None:
        org2 = OrganizationFactory()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")
        self.client.patch(_set_tier_url(org2.pk), {"price_tier": "BRONZE"}, format="json")

        response = self.client.get(_tier_history_url(self.org.pk))
        assert response.data["count"] == 1
        assert response.data["results"][0]["new_tier"] == "GOLD"

        response2 = self.client.get(_tier_history_url(org2.pk))
        assert response2.data["count"] == 1
        assert response2.data["results"][0]["new_tier"] == "BRONZE"

    def test_changed_by_username_in_response(self) -> None:
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")
        response = self.client.get(_tier_history_url(self.org.pk))
        entry = response.data["results"][0]
        assert entry["changed_by"] == self.employee.username
