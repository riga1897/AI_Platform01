"""
Тесты B2B-эндпоинтов: invite, stats, access и IsOrgMemberWithActiveOrg.

POST /api/v1/b2b/organizations/{id}/invite/
GET  /api/v1/b2b/organizations/{id}/stats/
GET  /api/v1/b2b/me/access/

Проверяют:
- Invite: существующий пользователь → мгновенное добавление, неизвестный email → pending,
  дублирующий инвайт, permission (CUSTOMER заблокирован, B2B — только своя организация)
- Stats: корректная агрегация, B2B-пользователь ограничен своей организацией
- Access: активная организация, неактивная организация, нет организации, нет профиля
- IsOrgMemberWithActiveOrg: все ветки permission-класса
"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import AnonymousUser, User
from django.test import RequestFactory
from rest_framework import status
from rest_framework.test import APIClient

from network.models import Organization, OrganizationInvite, UserProfile
from network.permissions import IsOrgMemberWithActiveOrg
from network.tests.factories import OrganizationFactory, UserFactory

# ---------------------------------------------------------------------------
# URL helpers
# ---------------------------------------------------------------------------

INVITE_URL = "/api/v1/b2b/organizations/{org_id}/invite/"
STATS_URL = "/api/v1/b2b/organizations/{org_id}/stats/"
ACCESS_URL = "/api/v1/b2b/me/access/"


def _invite_url(org_id: int) -> str:
    return INVITE_URL.format(org_id=org_id)


def _stats_url(org_id: int) -> str:
    return STATS_URL.format(org_id=org_id)


# ---------------------------------------------------------------------------
# Helper factories
# ---------------------------------------------------------------------------


def make_staff() -> User:
    return UserFactory(is_active=True, is_staff=True)


def make_employee() -> User:
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.EMPLOYEE
    profile.save()
    return user


def make_b2b(org: Organization) -> User:
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.B2B
    profile.organization = org
    profile.save()
    return user


def make_customer() -> User:
    user = UserFactory(is_active=True, is_staff=False)
    profile = user.profile
    profile.account_type = UserProfile.AccountType.CUSTOMER
    profile.save()
    return user


# ===========================================================================
# POST /api/v1/b2b/organizations/{id}/invite/
# ===========================================================================


@pytest.mark.django_db
class TestOrgInvitePermissions:
    """Проверка прав доступа к invite-эндпоинту."""

    def setup_method(self) -> None:
        self.org = OrganizationFactory()

    def test_anonymous_gets_401(self) -> None:
        client = APIClient()
        response = client.post(_invite_url(self.org.pk), {"email": "new@example.com"}, format="json")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_customer_gets_403(self) -> None:
        user = make_customer()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.post(_invite_url(self.org.pk), {"email": "new@example.com"}, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_employee_can_invite(self) -> None:
        user = make_employee()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.post(_invite_url(self.org.pk), {"email": "new@example.com"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED

    def test_staff_can_invite_to_any_org(self) -> None:
        user = make_staff()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.post(_invite_url(self.org.pk), {"email": "staff@example.com"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED

    def test_b2b_user_can_invite_to_own_org(self) -> None:
        user = make_b2b(self.org)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.post(_invite_url(self.org.pk), {"email": "invitee@example.com"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED

    def test_b2b_user_cannot_invite_to_other_org(self) -> None:
        other_org = OrganizationFactory()
        user = make_b2b(self.org)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.post(_invite_url(other_org.pk), {"email": "invitee@example.com"}, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_nonexistent_org_returns_404(self) -> None:
        user = make_staff()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.post(_invite_url(99999), {"email": "x@example.com"}, format="json")
        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestOrgInviteExistingUser:
    """Приглашение существующего пользователя → мгновенное добавление."""

    def setup_method(self) -> None:
        self.org = OrganizationFactory()
        self.inviter = make_staff()
        self.client = APIClient()
        self.client.force_authenticate(user=self.inviter)

    def test_existing_user_gets_accepted_invite(self) -> None:
        target = UserFactory(is_active=True, is_staff=False, email="existing@example.com")
        profile = target.profile
        profile.account_type = UserProfile.AccountType.CUSTOMER
        profile.save()

        response = self.client.post(_invite_url(self.org.pk), {"email": target.email}, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["accepted"] is True
        assert response.data["member_added"] is True

    def test_existing_user_profile_linked_to_org(self) -> None:
        target = UserFactory(is_active=True, is_staff=False, email="link@example.com")
        profile = target.profile
        profile.account_type = UserProfile.AccountType.CUSTOMER
        profile.save()

        self.client.post(_invite_url(self.org.pk), {"email": target.email}, format="json")

        profile.refresh_from_db()
        assert profile.organization == self.org

    def test_existing_user_account_type_upgraded_to_b2b(self) -> None:
        target = UserFactory(is_active=True, is_staff=False, email="upgrade@example.com")
        profile = target.profile
        profile.account_type = UserProfile.AccountType.CUSTOMER
        profile.save()

        self.client.post(_invite_url(self.org.pk), {"email": target.email}, format="json")

        profile.refresh_from_db()
        assert profile.account_type == UserProfile.AccountType.B2B

    def test_existing_user_invite_record_accepted(self) -> None:
        target = UserFactory(is_active=True, is_staff=False, email="invrecord@example.com")

        self.client.post(_invite_url(self.org.pk), {"email": target.email}, format="json")

        invite = OrganizationInvite.objects.get(organization=self.org, email=target.email)
        assert invite.accepted is True
        assert invite.accepted_at is not None


@pytest.mark.django_db
class TestOrgInviteUnknownEmail:
    """Приглашение несуществующего пользователя → pending-инвайт."""

    def setup_method(self) -> None:
        self.org = OrganizationFactory()
        self.inviter = make_staff()
        self.client = APIClient()
        self.client.force_authenticate(user=self.inviter)

    def test_unknown_email_creates_pending_invite(self) -> None:
        response = self.client.post(_invite_url(self.org.pk), {"email": "unknown@example.com"}, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["accepted"] is False
        assert response.data["member_added"] is False

    def test_pending_invite_record_created_in_db(self) -> None:
        email = "pending@example.com"
        self.client.post(_invite_url(self.org.pk), {"email": email}, format="json")

        invite = OrganizationInvite.objects.get(organization=self.org, email=email)
        assert invite.accepted is False

    def test_pending_invite_response_contains_email(self) -> None:
        email = "check@example.com"
        response = self.client.post(_invite_url(self.org.pk), {"email": email}, format="json")
        assert response.data["email"] == email


@pytest.mark.django_db
class TestOrgInviteDuplicate:
    """Повторное приглашение того же email."""

    def setup_method(self) -> None:
        self.org = OrganizationFactory()
        self.inviter = make_staff()
        self.client = APIClient()
        self.client.force_authenticate(user=self.inviter)

    def test_duplicate_pending_invite_returns_200(self) -> None:
        email = "dup@example.com"
        self.client.post(_invite_url(self.org.pk), {"email": email}, format="json")
        response = self.client.post(_invite_url(self.org.pk), {"email": email}, format="json")
        assert response.status_code == status.HTTP_200_OK

    def test_duplicate_accepted_invite_returns_200_already_member(self) -> None:
        target = UserFactory(is_active=True, is_staff=False, email="already@example.com")
        self.client.post(_invite_url(self.org.pk), {"email": target.email}, format="json")
        response = self.client.post(_invite_url(self.org.pk), {"email": target.email}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert response.data["member_added"] is False

    def test_no_duplicate_invite_records_in_db(self) -> None:
        email = "nodup@example.com"
        self.client.post(_invite_url(self.org.pk), {"email": email}, format="json")
        self.client.post(_invite_url(self.org.pk), {"email": email}, format="json")

        count = OrganizationInvite.objects.filter(organization=self.org, email=email).count()
        assert count == 1

    def test_invalid_email_returns_400(self) -> None:
        response = self.client.post(_invite_url(self.org.pk), {"email": "not-an-email"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_missing_email_returns_400(self) -> None:
        response = self.client.post(_invite_url(self.org.pk), {}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST


# ===========================================================================
# GET /api/v1/b2b/organizations/{id}/stats/
# ===========================================================================


@pytest.mark.django_db
class TestOrgStatsPermissions:
    """Проверка прав доступа к stats-эндпоинту."""

    def setup_method(self) -> None:
        self.org = OrganizationFactory()

    def test_anonymous_gets_401(self) -> None:
        client = APIClient()
        response = client.get(_stats_url(self.org.pk))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_customer_gets_403(self) -> None:
        user = make_customer()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_stats_url(self.org.pk))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_employee_gets_200(self) -> None:
        user = make_employee()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_stats_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK

    def test_staff_gets_200(self) -> None:
        user = make_staff()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_stats_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK

    def test_b2b_user_can_access_own_org_stats(self) -> None:
        user = make_b2b(self.org)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_stats_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK

    def test_b2b_user_cannot_access_other_org_stats(self) -> None:
        other_org = OrganizationFactory()
        user = make_b2b(self.org)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_stats_url(other_org.pk))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_nonexistent_org_returns_404(self) -> None:
        user = make_staff()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(_stats_url(99999))
        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestOrgStatsAggregation:
    """Проверка корректности агрегации данных в stats-эндпоинте."""

    def setup_method(self) -> None:
        self.org = OrganizationFactory()
        self.staff = make_staff()
        self.api_client = APIClient()
        self.api_client.force_authenticate(user=self.staff)

    def test_stats_response_contains_required_fields(self) -> None:
        response = self.api_client.get(_stats_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK
        data = response.data
        assert "organization" in data
        assert "members_count" in data
        assert "stats" in data
        assert "top_users" in data

    def test_stats_fields_present_in_stats_block(self) -> None:
        response = self.api_client.get(_stats_url(self.org.pk))
        stats = response.data["stats"]
        assert "total_interactions" in stats
        assert "total_tokens_input" in stats
        assert "total_tokens_output" in stats
        assert "avg_latency_ms" in stats
        assert "total_cost_usd" in stats

    def test_empty_org_returns_zero_stats(self) -> None:
        response = self.api_client.get(_stats_url(self.org.pk))
        stats = response.data["stats"]
        assert stats["total_interactions"] == 0
        assert stats["total_tokens_input"] == 0
        assert stats["total_tokens_output"] == 0

    def test_members_count_reflects_org_members(self) -> None:
        make_b2b(self.org)
        make_b2b(self.org)
        response = self.api_client.get(_stats_url(self.org.pk))
        assert response.data["members_count"] == 2

    def test_stats_aggregation_with_ai_interactions(self) -> None:
        from decimal import Decimal

        from ai_assistant.models import AIInteraction

        member = make_b2b(self.org)
        AIInteraction.objects.create(
            user=member,
            provider="openai",
            input_messages=[{"role": "user", "content": "test"}],
            output="response",
            tokens_input=100,
            tokens_output=50,
            latency_ms=200,
            cost_usd=Decimal("0.001"),
        )
        AIInteraction.objects.create(
            user=member,
            provider="openai",
            input_messages=[{"role": "user", "content": "test2"}],
            output="response2",
            tokens_input=200,
            tokens_output=100,
            latency_ms=400,
            cost_usd=Decimal("0.002"),
        )

        response = self.api_client.get(_stats_url(self.org.pk))
        stats = response.data["stats"]
        assert stats["total_interactions"] == 2
        assert stats["total_tokens_input"] == 300
        assert stats["total_tokens_output"] == 150

    def test_stats_isolates_interactions_to_org_members(self) -> None:
        from decimal import Decimal

        from ai_assistant.models import AIInteraction

        member = make_b2b(self.org)
        outsider = make_customer()

        AIInteraction.objects.create(
            user=member,
            provider="openai",
            input_messages=[{"role": "user", "content": "member msg"}],
            output="ok",
            tokens_input=50,
            tokens_output=25,
            latency_ms=100,
            cost_usd=Decimal("0.001"),
        )
        AIInteraction.objects.create(
            user=outsider,
            provider="openai",
            input_messages=[{"role": "user", "content": "outsider msg"}],
            output="ok",
            tokens_input=999,
            tokens_output=999,
            latency_ms=999,
            cost_usd=Decimal("0.999"),
        )

        response = self.api_client.get(_stats_url(self.org.pk))
        stats = response.data["stats"]
        assert stats["total_interactions"] == 1
        assert stats["total_tokens_input"] == 50

    def test_organization_info_in_response(self) -> None:
        response = self.api_client.get(_stats_url(self.org.pk))
        org_data = response.data["organization"]
        assert org_data["id"] == self.org.pk
        assert org_data["name"] == self.org.name
        assert "is_active" in org_data


# ===========================================================================
# GET /api/v1/b2b/me/access/
# ===========================================================================


@pytest.mark.django_db
class TestB2BAccessEndpoint:
    """Проверка эндпоинта статуса корпоративного доступа."""

    def test_unauthenticated_gets_401(self) -> None:
        client = APIClient()
        response = client.get(ACCESS_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_user_with_active_org_has_corporate_access(self) -> None:
        org = OrganizationFactory(is_active=True)
        user = make_b2b(org)
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get(ACCESS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["has_corporate_access"] is True
        assert response.data["reason"] == "active"

    def test_user_with_inactive_org_has_no_corporate_access(self) -> None:
        org = OrganizationFactory(is_active=False)
        user = make_b2b(org)
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get(ACCESS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["has_corporate_access"] is False
        assert response.data["reason"] == "org_inactive"

    def test_user_without_org_has_no_corporate_access(self) -> None:
        user = make_customer()
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get(ACCESS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["has_corporate_access"] is False
        assert response.data["reason"] == "no_organization"
        assert response.data["organization"] is None

    def test_user_without_profile_returns_no_profile_reason(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        UserProfile.objects.filter(user=user).delete()
        fresh_user = User.objects.get(pk=user.pk)

        client = APIClient()
        client.force_authenticate(user=fresh_user)

        response = client.get(ACCESS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["has_corporate_access"] is False
        assert response.data["reason"] == "no_profile"

    def test_response_contains_org_info_when_org_present(self) -> None:
        org = OrganizationFactory(is_active=True)
        user = make_b2b(org)
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get(ACCESS_URL)

        org_data = response.data["organization"]
        assert org_data is not None
        assert org_data["id"] == org.pk
        assert org_data["name"] == org.name
        assert org_data["inn"] == org.inn
        assert "is_active" in org_data

    def test_employee_with_active_org_has_corporate_access(self) -> None:
        org = OrganizationFactory(is_active=True)
        user = make_employee()
        profile = user.profile
        profile.organization = org
        profile.save()
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get(ACCESS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["has_corporate_access"] is True

    def test_response_contains_account_type(self) -> None:
        org = OrganizationFactory(is_active=True)
        user = make_b2b(org)
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get(ACCESS_URL)

        assert "account_type" in response.data
        assert response.data["account_type"] == UserProfile.AccountType.B2B

    def test_customer_without_org_returns_no_organization(self) -> None:
        user = make_customer()
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get(ACCESS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["organization"] is None


# ===========================================================================
# IsOrgMemberWithActiveOrg permission class
# ===========================================================================


@pytest.mark.django_db
class TestIsOrgMemberWithActiveOrg:
    """Тесты permission-класса IsOrgMemberWithActiveOrg."""

    def setup_method(self) -> None:
        self.permission = IsOrgMemberWithActiveOrg()
        self.factory = RequestFactory()

    def _make_request(self, user: object) -> object:
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        return request

    def test_anonymous_user_denied(self) -> None:
        request = self.factory.get("/")
        request.user = AnonymousUser()
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_inactive_user_denied(self) -> None:
        user = UserFactory(is_active=False, is_staff=False)
        request = self._make_request(user)
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_staff_user_allowed_without_org_check(self) -> None:
        user = UserFactory(is_active=True, is_staff=True)
        request = self._make_request(user)
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_b2b_with_active_org_allowed(self) -> None:
        org = OrganizationFactory(is_active=True)
        user = make_b2b(org)
        request = self._make_request(user)
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_b2b_with_inactive_org_denied(self) -> None:
        org = OrganizationFactory(is_active=False)
        user = make_b2b(org)
        request = self._make_request(user)
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_b2b_without_org_denied(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        profile = user.profile
        profile.account_type = UserProfile.AccountType.B2B
        profile.organization = None
        profile.save()
        request = self._make_request(user)
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_employee_with_active_org_allowed(self) -> None:
        org = OrganizationFactory(is_active=True)
        user = make_employee()
        profile = user.profile
        profile.organization = org
        profile.save()
        request = self._make_request(user)
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_customer_denied(self) -> None:
        user = make_customer()
        request = self._make_request(user)
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_no_profile_denied(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        UserProfile.objects.filter(user=user).delete()
        fresh_user = User.objects.get(pk=user.pk)
        request = self._make_request(fresh_user)
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_permission_message_contains_keyword(self) -> None:
        assert "организаци" in self.permission.message.lower()

    def test_admin_account_type_with_active_org_allowed(self) -> None:
        org = OrganizationFactory(is_active=True)
        user = UserFactory(is_active=True, is_staff=False)
        profile = user.profile
        profile.account_type = UserProfile.AccountType.ADMIN
        profile.organization = org
        profile.save()
        request = self._make_request(user)
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]
