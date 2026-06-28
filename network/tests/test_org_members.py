"""Тесты для эндпоинта /api/v1/organizations/{org_id}/members/."""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from network.models import Organization, UserProfile

User = get_user_model()


@pytest.fixture
def org_alpha(db):
    return Organization.objects.create(
        name="Альфа",
        inn="1234567890",
        legal_address="г. Москва",
        contact_person="Иван",
        contact_email="alpha@test.com",
    )


@pytest.fixture
def org_beta(db):
    return Organization.objects.create(
        name="Бета",
        inn="0987654321",
        legal_address="г. СПб",
        contact_person="Мария",
        contact_email="beta@test.com",
    )


def _make_user(username, account_type, org=None):
    u = User.objects.create_user(username=username, email=f"{username}@test.com", password="pass")
    profile = UserProfile.objects.get(user=u)
    profile.account_type = account_type
    profile.organization = org
    profile.save(update_fields=["account_type", "organization"])
    return User.objects.get(pk=u.pk)


def _auth_client(user):
    c = APIClient()
    c.force_authenticate(user=user)
    return c


def _url(org_id):
    return reverse("org-members", kwargs={"org_id": org_id})


class TestOrgMembersAuth:
    def test_unauthenticated_returns_401(self, org_alpha):
        resp = APIClient().get(_url(org_alpha.pk))
        assert resp.status_code == 401

    def test_customer_returns_403(self, org_alpha, db):
        u = _make_user("cust", "CUSTOMER")
        resp = _auth_client(u).get(_url(org_alpha.pk))
        assert resp.status_code == 403

    def test_employee_can_see_any_org(self, org_alpha, org_beta, db):
        emp = _make_user("emp1", "EMPLOYEE", org_alpha)
        client = _auth_client(emp)
        for org in [org_alpha, org_beta]:
            resp = client.get(_url(org.pk))
            assert resp.status_code == 200

    def test_b2b_user_sees_own_org(self, org_alpha, db):
        b2b = _make_user("b2b1", "B2B", org_alpha)
        resp = _auth_client(b2b).get(_url(org_alpha.pk))
        assert resp.status_code == 200
        assert resp.data["organization"]["id"] == org_alpha.pk

    def test_b2b_user_cannot_see_other_org(self, org_alpha, org_beta, db):
        b2b = _make_user("b2b2", "B2B", org_alpha)
        resp = _auth_client(b2b).get(_url(org_beta.pk))
        assert resp.status_code == 403

    def test_staff_user_can_see_any_org(self, org_alpha, org_beta, db):
        staff = User.objects.create_user(username="staffuser", email="staff@test.com", password="x", is_staff=True)
        client = _auth_client(staff)
        for org in [org_alpha, org_beta]:
            resp = client.get(_url(org.pk))
            assert resp.status_code == 200

    def test_404_for_nonexistent_org(self, db):
        emp = _make_user("emp2", "EMPLOYEE")
        resp = _auth_client(emp).get(_url(99999))
        assert resp.status_code == 404


class TestOrgMembersData:
    def test_response_structure(self, org_alpha, db):
        emp = _make_user("emp3", "EMPLOYEE", org_alpha)
        member = _make_user("member1", "B2B", org_alpha)
        resp = _auth_client(emp).get(_url(org_alpha.pk))
        assert resp.status_code == 200
        data = resp.data
        assert "organization" in data
        assert "members_count" in data
        assert "members" in data
        assert data["organization"]["inn"] == org_alpha.inn

    def test_members_count_is_correct(self, org_alpha, db):
        emp = _make_user("emp4", "EMPLOYEE", org_alpha)
        _make_user("m1", "B2B", org_alpha)
        _make_user("m2", "B2B", org_alpha)
        resp = _auth_client(emp).get(_url(org_alpha.pk))
        assert resp.data["members_count"] >= 2

    def test_member_fields(self, org_alpha, db):
        emp = _make_user("emp5", "EMPLOYEE", org_alpha)
        resp = _auth_client(emp).get(_url(org_alpha.pk))
        if resp.data["members"]:
            m = resp.data["members"][0]
            assert "username" in m
            assert "email" in m
            assert "account_type" in m
            assert "two_factor_enabled" in m

    def test_empty_org_returns_zero_members(self, org_beta, db):
        emp = _make_user("emp6", "EMPLOYEE")
        resp = _auth_client(emp).get(_url(org_beta.pk))
        assert resp.status_code == 200
        assert resp.data["members_count"] == 0
        assert resp.data["members"] == []
