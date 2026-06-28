"""
Тесты прав доступа приложения network.

Проверяют работу всех permission-классов:
- IsActiveEmployee (ролевой guard для внутренних ресурсов)
- IsCustomer, IsB2BBuyer, IsNodeStaff (ролевая модель Этапа 0.5a)

Примечание: сигнал post_save авто-создаёт UserProfile при создании User.
  - is_staff=True → account_type=ADMIN
  - is_staff=False → account_type=CUSTOMER
Тесты обновляют account_type через user.profile.account_type = ...
"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory

from network.models import UserProfile
from network.permissions import IsActiveEmployee, IsAuthenticatedOrgActive, IsB2BBuyer, IsCustomer, IsEmployeeOrB2B, IsNodeStaff, Requires2FA
from network.tests.factories import OrganizationFactory, UserFactory


def set_account_type(user: object, account_type: str) -> None:
    """Вспомогательная функция: обновить account_type профиля пользователя."""
    profile = user.profile  # type: ignore[attr-defined]
    profile.account_type = account_type
    profile.save()


@pytest.mark.django_db
class TestIsActiveEmployee:
    """Тесты permission-класса IsActiveEmployee.

    IsActiveEmployee охраняет внутренние ресурсы компании.
    Пропускает: is_staff=True, UserProfile.EMPLOYEE, UserProfile.ADMIN.
    Блокирует: CUSTOMER, B2B, пользователей без профиля (is_staff=False),
    неактивных, анонимных.
    """

    def setup_method(self) -> None:
        self.permission = IsActiveEmployee()
        self.factory = RequestFactory()

    def test_staff_user_has_access(self) -> None:
        """is_staff=True — доступ разрешён (Django-администратор)."""
        user = UserFactory(is_active=True, is_staff=True)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_employee_profile_has_access(self) -> None:
        """Профиль EMPLOYEE (is_staff=False) — доступ разрешён."""
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.EMPLOYEE)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_admin_profile_has_access(self) -> None:
        """Профиль ADMIN (is_staff=False) — доступ разрешён."""
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.ADMIN)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_customer_profile_denied(self) -> None:
        """Профиль CUSTOMER (is_staff=False) — доступ запрещён для внутренних ресурсов."""
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.CUSTOMER)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_b2b_profile_denied(self) -> None:
        """Профиль B2B (is_staff=False) — доступ запрещён для внутренних ресурсов."""
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.B2B)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_inactive_staff_user_denied(self) -> None:
        """Неактивный пользователь (is_staff=True) — доступ запрещён."""
        user = UserFactory(is_active=False, is_staff=True)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_anonymous_user_denied(self) -> None:
        """Анонимный пользователь — доступ запрещён."""
        request = self.factory.get("/")
        request.user = AnonymousUser()
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_permission_message(self) -> None:
        assert "активным сотрудникам" in self.permission.message


@pytest.mark.django_db
class TestIsCustomer:
    """Тесты permission-класса IsCustomer."""

    def setup_method(self) -> None:
        self.permission = IsCustomer()
        self.factory = RequestFactory()

    def test_customer_user_has_access(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.CUSTOMER)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_b2b_user_denied(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.B2B)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_employee_user_denied(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.EMPLOYEE)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_inactive_customer_denied(self) -> None:
        user = UserFactory(is_active=False, is_staff=False)
        set_account_type(user, UserProfile.AccountType.CUSTOMER)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_anonymous_denied(self) -> None:
        request = self.factory.get("/")
        request.user = AnonymousUser()
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_permission_message(self) -> None:
        assert "покупателям" in self.permission.message


@pytest.mark.django_db
class TestIsB2BBuyer:
    """Тесты permission-класса IsB2BBuyer."""

    def setup_method(self) -> None:
        self.permission = IsB2BBuyer()
        self.factory = RequestFactory()

    def test_b2b_user_has_access(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.B2B)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_customer_user_denied(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.CUSTOMER)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_inactive_b2b_denied(self) -> None:
        user = UserFactory(is_active=False, is_staff=False)
        set_account_type(user, UserProfile.AccountType.B2B)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_anonymous_denied(self) -> None:
        request = self.factory.get("/")
        request.user = AnonymousUser()
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_permission_message(self) -> None:
        assert "B2B" in self.permission.message


@pytest.mark.django_db
class TestIsNodeStaff:
    """Тесты permission-класса IsNodeStaff."""

    def setup_method(self) -> None:
        self.permission = IsNodeStaff()
        self.factory = RequestFactory()

    def test_employee_has_access(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.EMPLOYEE)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_admin_has_access(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.ADMIN)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_customer_denied(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.CUSTOMER)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_b2b_denied(self) -> None:
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.B2B)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_inactive_employee_denied(self) -> None:
        user = UserFactory(is_active=False, is_staff=False)
        set_account_type(user, UserProfile.AccountType.EMPLOYEE)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_anonymous_denied(self) -> None:
        request = self.factory.get("/")
        request.user = AnonymousUser()
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_permission_message(self) -> None:
        assert "сотрудникам" in self.permission.message


def _user_without_profile(factory_obj: RequestFactory) -> tuple:
    """Создаёт пользователя без профиля и request для него.

    Профиль удаляется через ORM, а затем загружается свежая копия User,
    чтобы Django-дескриптор не брал закэшированный профиль.
    """
    from django.contrib.auth.models import User

    user = UserFactory(is_active=True, is_staff=False)
    UserProfile.objects.filter(user=user).delete()
    fresh_user = User.objects.get(pk=user.pk)
    request = factory_obj.get("/")
    request.user = fresh_user  # type: ignore[assignment]
    return fresh_user, request


@pytest.mark.django_db
class TestPermissionsNoProfileBranch:
    """Покрывает except AttributeError ветки во всех permission-классах.

    Профиль пользователя удаляется вручную, чтобы вызвать
    RelatedObjectDoesNotExist (подкласс AttributeError).
    """

    def setup_method(self) -> None:
        self.factory = RequestFactory()

    def test_is_active_employee_no_profile_denied(self) -> None:
        _, request = _user_without_profile(self.factory)
        assert IsActiveEmployee().has_permission(request, None) is False  # type: ignore[arg-type]

    def test_is_customer_no_profile_denied(self) -> None:
        _, request = _user_without_profile(self.factory)
        assert IsCustomer().has_permission(request, None) is False  # type: ignore[arg-type]

    def test_is_b2b_buyer_no_profile_denied(self) -> None:
        _, request = _user_without_profile(self.factory)
        assert IsB2BBuyer().has_permission(request, None) is False  # type: ignore[arg-type]

    def test_is_node_staff_no_profile_denied(self) -> None:
        _, request = _user_without_profile(self.factory)
        assert IsNodeStaff().has_permission(request, None) is False  # type: ignore[arg-type]

    def test_is_employee_or_b2b_no_profile_denied(self) -> None:
        _, request = _user_without_profile(self.factory)
        assert IsEmployeeOrB2B().has_permission(request, None) is False  # type: ignore[arg-type]

    def test_requires_2fa_unauthenticated_denied(self) -> None:
        request = self.factory.get("/")
        request.user = AnonymousUser()
        assert Requires2FA().has_permission(request, None) is False  # type: ignore[arg-type]

    def test_requires_2fa_no_profile_allowed(self) -> None:
        """Пользователь без профиля — Requires2FA разрешает (except AttributeError → True)."""
        _, request = _user_without_profile(self.factory)
        assert Requires2FA().has_permission(request, None) is True  # type: ignore[arg-type]


@pytest.mark.django_db
class TestIsAuthenticatedOrgActive:
    """Тесты permission-класса IsAuthenticatedOrgActive для AI-эндпоинтов.

    B2B-пользователи должны иметь доступ к AI Shop независимо от статуса
    организации: в розничном магазине они действуют как частные покупатели.
    """

    def setup_method(self) -> None:
        self.permission = IsAuthenticatedOrgActive()
        self.factory = RequestFactory()

    def test_anonymous_denied(self) -> None:
        """Анонимный пользователь — доступ запрещён."""
        request = self.factory.get("/")
        request.user = AnonymousUser()
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_inactive_user_denied(self) -> None:
        """Неактивный пользователь — доступ запрещён."""
        user = UserFactory(is_active=False, is_staff=False)
        set_account_type(user, UserProfile.AccountType.CUSTOMER)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is False  # type: ignore[arg-type]

    def test_customer_allowed(self) -> None:
        """CUSTOMER — доступ разрешён."""
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.CUSTOMER)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_employee_allowed(self) -> None:
        """EMPLOYEE — доступ разрешён."""
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.EMPLOYEE)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_staff_allowed(self) -> None:
        """is_staff=True — доступ разрешён."""
        user = UserFactory(is_active=True, is_staff=True)
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_b2b_with_active_org_allowed(self) -> None:
        """B2B с активной организацией — доступ разрешён."""
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.B2B)
        org = OrganizationFactory(is_active=True)
        user.profile.organization = org
        user.profile.save()
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_b2b_with_inactive_org_allowed(self) -> None:
        """B2B с неактивной организацией — доступ разрешён (AI Shop открыт для всех B2B)."""
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.B2B)
        org = OrganizationFactory(is_active=False)
        user.profile.organization = org
        user.profile.save()
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]

    def test_b2b_without_org_allowed(self) -> None:
        """B2B без организации — доступ разрешён (AI Shop открыт для всех B2B)."""
        user = UserFactory(is_active=True, is_staff=False)
        set_account_type(user, UserProfile.AccountType.B2B)
        user.profile.organization = None
        user.profile.save()
        request = self.factory.get("/")
        request.user = user  # type: ignore[assignment]
        assert self.permission.has_permission(request, None) is True  # type: ignore[arg-type]
