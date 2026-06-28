"""
Тесты для истории изменений тира B2B-пользователя (self-access).

GET /api/v1/b2b/me/tier-history/

Проверяют:
- Анонимный пользователь → 401
- CUSTOMER → 403
- EMPLOYEE → 403
- B2B без организации → 403
- B2B с организацией → 200
- Ответ содержит обязательные поля (organization_id, organization_name, count, results)
- Запись содержит: id, old_tier, new_tier, old_tier_display, new_tier_display, changed_by, changed_at
- Пустая история — пустой results []
- История возвращается только для своей организации
- История отсортирована новые сначала
- changed_by содержит username сотрудника
"""

from __future__ import annotations

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from network.models import Organization, PriceTierChangeLog, UserProfile
from network.tests.factories import OrganizationFactory, UserFactory

ME_TIER_HISTORY_URL = "/api/v1/b2b/me/tier-history/"


def make_b2b(org: Organization | None = None):
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.B2B
    if org is not None:
        profile.organization = org
    profile.save()
    return user


def make_employee():
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.EMPLOYEE
    profile.save()
    return user


def make_customer():
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.CUSTOMER
    profile.save()
    return user


def make_staff():
    return UserFactory(is_active=True, is_staff=True)


@pytest.mark.django_db
class TestB2BMeTierHistoryPermissions:
    """Проверка прав доступа к GET /api/v1/b2b/me/tier-history/."""

    def test_anonymous_gets_401(self) -> None:
        client = APIClient()
        response = client.get(ME_TIER_HISTORY_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_customer_gets_403(self) -> None:
        user = make_customer()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(ME_TIER_HISTORY_URL)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_employee_gets_403(self) -> None:
        user = make_employee()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(ME_TIER_HISTORY_URL)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_staff_gets_403(self) -> None:
        user = make_staff()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(ME_TIER_HISTORY_URL)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_b2b_without_org_gets_403(self) -> None:
        user = make_b2b(org=None)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(ME_TIER_HISTORY_URL)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_b2b_with_org_gets_200(self) -> None:
        org = OrganizationFactory()
        user = make_b2b(org)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(ME_TIER_HISTORY_URL)
        assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
class TestB2BMeTierHistoryData:
    """Проверка данных GET /api/v1/b2b/me/tier-history/."""

    def setup_method(self) -> None:
        self.org = OrganizationFactory()
        self.b2b_user = make_b2b(self.org)
        self.client = APIClient()
        self.client.force_authenticate(user=self.b2b_user)

    def test_empty_history_returns_empty_results(self) -> None:
        response = self.client.get(ME_TIER_HISTORY_URL)
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 0
        assert response.data["results"] == []

    def test_response_contains_required_top_level_fields(self) -> None:
        response = self.client.get(ME_TIER_HISTORY_URL)
        assert "organization_id" in response.data
        assert "organization_name" in response.data
        assert "count" in response.data
        assert "results" in response.data

    def test_organization_id_matches_own_org(self) -> None:
        response = self.client.get(ME_TIER_HISTORY_URL)
        assert response.data["organization_id"] == self.org.pk

    def test_organization_name_matches_own_org(self) -> None:
        response = self.client.get(ME_TIER_HISTORY_URL)
        assert response.data["organization_name"] == self.org.name

    def test_entry_contains_required_fields(self) -> None:
        changed_by = make_staff()
        PriceTierChangeLog.objects.create(
            organization=self.org,
            changed_by=changed_by,
            old_tier=Organization.PriceTier.RETAIL,
            new_tier=Organization.PriceTier.GOLD,
        )
        response = self.client.get(ME_TIER_HISTORY_URL)
        assert response.data["count"] == 1
        entry = response.data["results"][0]
        assert "id" in entry
        assert "old_tier" in entry
        assert "new_tier" in entry
        assert "old_tier_display" in entry
        assert "new_tier_display" in entry
        assert "changed_by" in entry
        assert "changed_at" in entry

    def test_entry_old_and_new_tier_values(self) -> None:
        PriceTierChangeLog.objects.create(
            organization=self.org,
            changed_by=make_staff(),
            old_tier=Organization.PriceTier.RETAIL,
            new_tier=Organization.PriceTier.SILVER,
        )
        response = self.client.get(ME_TIER_HISTORY_URL)
        entry = response.data["results"][0]
        assert entry["old_tier"] == "RETAIL"
        assert entry["new_tier"] == "SILVER"

    def test_entry_changed_by_is_username(self) -> None:
        changed_by = make_staff()
        PriceTierChangeLog.objects.create(
            organization=self.org,
            changed_by=changed_by,
            old_tier=Organization.PriceTier.RETAIL,
            new_tier=Organization.PriceTier.BRONZE,
        )
        response = self.client.get(ME_TIER_HISTORY_URL)
        entry = response.data["results"][0]
        assert entry["changed_by"] == changed_by.username

    def test_entry_changed_by_is_none_when_no_user(self) -> None:
        PriceTierChangeLog.objects.create(
            organization=self.org,
            changed_by=None,
            old_tier=Organization.PriceTier.RETAIL,
            new_tier=Organization.PriceTier.GOLD,
        )
        response = self.client.get(ME_TIER_HISTORY_URL)
        entry = response.data["results"][0]
        assert entry["changed_by"] is None

    def test_history_ordered_newest_first(self) -> None:
        from django.utils import timezone
        import datetime

        now = timezone.now()
        PriceTierChangeLog.objects.create(
            organization=self.org,
            old_tier=Organization.PriceTier.RETAIL,
            new_tier=Organization.PriceTier.BRONZE,
        )
        PriceTierChangeLog.objects.create(
            organization=self.org,
            old_tier=Organization.PriceTier.BRONZE,
            new_tier=Organization.PriceTier.SILVER,
        )
        PriceTierChangeLog.objects.create(
            organization=self.org,
            old_tier=Organization.PriceTier.SILVER,
            new_tier=Organization.PriceTier.GOLD,
        )

        response = self.client.get(ME_TIER_HISTORY_URL)
        results = response.data["results"]
        assert len(results) == 3
        assert results[0]["new_tier"] == "GOLD"
        assert results[1]["new_tier"] == "SILVER"
        assert results[2]["new_tier"] == "BRONZE"

    def test_count_reflects_actual_entries(self) -> None:
        for tier in [Organization.PriceTier.BRONZE, Organization.PriceTier.SILVER, Organization.PriceTier.GOLD]:
            PriceTierChangeLog.objects.create(
                organization=self.org,
                old_tier=Organization.PriceTier.RETAIL,
                new_tier=tier,
            )
        response = self.client.get(ME_TIER_HISTORY_URL)
        assert response.data["count"] == 3
        assert len(response.data["results"]) == 3

    def test_only_own_org_history_returned(self) -> None:
        other_org = OrganizationFactory()
        PriceTierChangeLog.objects.create(
            organization=self.org,
            old_tier=Organization.PriceTier.RETAIL,
            new_tier=Organization.PriceTier.GOLD,
        )
        PriceTierChangeLog.objects.create(
            organization=other_org,
            old_tier=Organization.PriceTier.RETAIL,
            new_tier=Organization.PriceTier.BRONZE,
        )

        response = self.client.get(ME_TIER_HISTORY_URL)
        assert response.data["count"] == 1
        assert response.data["results"][0]["new_tier"] == "GOLD"

    def test_second_b2b_user_in_same_org_sees_same_history(self) -> None:
        second_b2b = make_b2b(self.org)
        PriceTierChangeLog.objects.create(
            organization=self.org,
            old_tier=Organization.PriceTier.RETAIL,
            new_tier=Organization.PriceTier.SILVER,
        )

        second_client = APIClient()
        second_client.force_authenticate(user=second_b2b)
        response = second_client.get(ME_TIER_HISTORY_URL)
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 1
        assert response.data["results"][0]["new_tier"] == "SILVER"

    def test_b2b_in_other_org_does_not_see_this_orgs_history(self) -> None:
        other_org = OrganizationFactory()
        other_b2b = make_b2b(other_org)
        PriceTierChangeLog.objects.create(
            organization=self.org,
            old_tier=Organization.PriceTier.RETAIL,
            new_tier=Organization.PriceTier.GOLD,
        )

        other_client = APIClient()
        other_client.force_authenticate(user=other_b2b)
        response = other_client.get(ME_TIER_HISTORY_URL)
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 0
