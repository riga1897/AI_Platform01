"""
Тесты self-service кабинета /api/v1/me/.

Проверяют:
- GET /api/v1/me/         — профиль текущего пользователя
- PATCH /api/v1/me/       — обновление (phone, first_name, last_name)
- DELETE /api/v1/me/      — запрос на удаление данных
- GET /api/v1/me/orders/  — только заказы текущего пользователя
- GET /api/v1/me/returns/ — только возвраты текущего пользователя
- POST /api/v1/me/consent/ — принятие согласия

Безопасность:
- Анон → 401
- Пользователь видит только свои данные
"""

from __future__ import annotations

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from network.models import Order, ReturnRequest, UserProfile
from network.tests.factories import (
    FactoryNodeFactory,
    ProductFactory,
    UserFactory,
)

ME_URL = "/api/v1/me/"
ORDERS_URL = "/api/v1/me/orders/"
RETURNS_URL = "/api/v1/me/returns/"
CONSENT_URL = "/api/v1/me/consent/"
LOGIN_HISTORY_URL = "/api/v1/me/login-history/"


def _client_for(user: object) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)  # type: ignore[arg-type]
    return client


@pytest.mark.django_db
class TestMeGet:
    """GET /api/v1/me/ — профиль текущего пользователя."""

    def test_get_own_profile(self) -> None:
        """Аутентифицированный пользователь получает свой профиль."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _client_for(user)

        response = client.get(ME_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["email"] == user.email
        assert response.data["username"] == user.username
        assert "account_type" in response.data
        assert "loyalty_points" in response.data
        assert "two_factor_enabled" in response.data

    def test_anonymous_returns_401(self) -> None:
        """Анонимный → 401."""
        response = APIClient().get(ME_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_profile_contains_consent_fields(self) -> None:
        """Профиль содержит поля consent_date и data_deletion_requested."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _client_for(user)

        response = client.get(ME_URL)

        assert "consent_date" in response.data
        assert "data_deletion_requested" in response.data


@pytest.mark.django_db
class TestMePatch:
    """PATCH /api/v1/me/ — обновление профиля."""

    def test_patch_phone(self) -> None:
        """Можно обновить телефон."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _client_for(user)

        response = client.patch(ME_URL, {"phone": "+79001234567"})

        assert response.status_code == status.HTTP_200_OK
        user.profile.refresh_from_db()
        assert user.profile.phone == "+79001234567"

    def test_patch_first_last_name(self) -> None:
        """Можно обновить имя и фамилию."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _client_for(user)

        response = client.patch(ME_URL, {"first_name": "Иван", "last_name": "Иванов"})

        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.first_name == "Иван"
        assert user.last_name == "Иванов"

    def test_patch_cannot_change_account_type(self) -> None:
        """Нельзя изменить account_type через PATCH /me/."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _client_for(user)

        response = client.patch(ME_URL, {"account_type": "ADMIN"})

        assert response.status_code == status.HTTP_200_OK
        user.profile.refresh_from_db()
        assert user.profile.account_type == UserProfile.AccountType.CUSTOMER

    def test_patch_anonymous_returns_401(self) -> None:
        """Анонимный → 401."""
        response = APIClient().patch(ME_URL, {"phone": "+79001111111"})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestMeDelete:
    """DELETE /api/v1/me/ — запрос на удаление данных."""

    def test_delete_sets_flag(self) -> None:
        """DELETE выставляет флаг data_deletion_requested=True."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _client_for(user)

        response = client.delete(ME_URL)

        assert response.status_code == status.HTTP_200_OK
        user.profile.refresh_from_db()
        assert user.profile.data_deletion_requested is True

    def test_delete_anonymous_returns_401(self) -> None:
        """Анонимный → 401."""
        response = APIClient().delete(ME_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestMeOrders:
    """GET /api/v1/me/orders/ — только свои заказы."""

    def _make_order(self, buyer: object) -> Order:
        node = FactoryNodeFactory()
        return Order.objects.create(
            buyer=buyer,  # type: ignore[arg-type]
            seller_node=node,
            status=Order.Status.PENDING,
            total_amount="1000.00",
        )

    def test_returns_own_orders(self) -> None:
        """Пользователь видит только свои заказы."""
        user = UserFactory(is_active=True, is_staff=False)
        other = UserFactory(is_active=True, is_staff=False)
        self._make_order(user)
        self._make_order(user)
        self._make_order(other)

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2

    def test_no_orders_returns_empty_list(self) -> None:
        """Нет заказов → пустой список."""
        user = UserFactory(is_active=True, is_staff=False)

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data == []

    def test_anonymous_returns_401(self) -> None:
        """Анонимный → 401."""
        response = APIClient().get(ORDERS_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestMeReturns:
    """GET /api/v1/me/returns/ — только свои возвраты."""

    def _make_return(self, buyer: object) -> ReturnRequest:
        node = FactoryNodeFactory()
        product = ProductFactory(network_node=node)
        return ReturnRequest.objects.create(
            buyer=buyer,  # type: ignore[arg-type]
            product=product,
            node=node,
            reason=ReturnRequest.Reason.DEFECT,
            description="Брак",
        )

    def test_returns_own_returns(self) -> None:
        """Пользователь видит только свои заявки на возврат."""
        user = UserFactory(is_active=True, is_staff=False)
        other = UserFactory(is_active=True, is_staff=False)
        self._make_return(user)
        self._make_return(other)

        response = _client_for(user).get(RETURNS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1

    def test_anonymous_returns_401(self) -> None:
        """Анонимный → 401."""
        response = APIClient().get(RETURNS_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestMeConsent:
    """POST /api/v1/me/consent/ — принятие согласия 152-ФЗ."""

    def test_consent_sets_date(self) -> None:
        """POST /consent/ выставляет consent_date."""
        user = UserFactory(is_active=True, is_staff=False)
        assert user.profile.consent_date is None

        response = _client_for(user).post(CONSENT_URL)

        assert response.status_code == status.HTTP_200_OK
        user.profile.refresh_from_db()
        assert user.profile.consent_date is not None

    def test_consent_idempotent(self) -> None:
        """Повторный вызов обновляет дату, не создаёт дублей."""
        user = UserFactory(is_active=True, is_staff=False)
        client = _client_for(user)

        client.post(CONSENT_URL)
        user.profile.refresh_from_db()
        first_date = user.profile.consent_date

        client.post(CONSENT_URL)
        user.profile.refresh_from_db()

        assert user.profile.consent_date >= first_date  # type: ignore[operator]

    def test_consent_anonymous_returns_401(self) -> None:
        """Анонимный → 401."""
        response = APIClient().post(CONSENT_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestRequires2FAEnforcement:
    """
    Requires2FA: B2B/EMPLOYEE без 2FA → 403; с 2FA → 200; CUSTOMER всегда → 200.

    Проверяем на /api/v1/me/ (MeView).
    """

    def _set_account_type(self, user: object, account_type: str, two_factor_enabled: bool = False) -> None:
        profile = user.profile  # type: ignore[union-attr]
        profile.account_type = account_type
        profile.two_factor_enabled = two_factor_enabled
        profile.save()

    def test_b2b_without_2fa_gets_403(self) -> None:
        """B2B без two_factor_enabled=True → 403 на /api/v1/me/."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.B2B, two_factor_enabled=False)

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert "2FA" in str(response.data.get("detail", ""))

    def test_b2b_with_2fa_gets_200(self) -> None:
        """B2B с two_factor_enabled=True → 200 на /api/v1/me/."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.B2B, two_factor_enabled=True)

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_200_OK

    def test_employee_without_2fa_gets_403(self) -> None:
        """EMPLOYEE без two_factor_enabled=True → 403 на /api/v1/me/."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.EMPLOYEE, two_factor_enabled=False)

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_employee_with_2fa_gets_200(self) -> None:
        """EMPLOYEE с two_factor_enabled=True → 200."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.EMPLOYEE, two_factor_enabled=True)

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_200_OK

    def test_customer_without_2fa_gets_200(self) -> None:
        """CUSTOMER без 2FA → 200 (Requires2FA не применяется к CUSTOMER)."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.CUSTOMER, two_factor_enabled=False)

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_200_OK

    def test_b2b_without_2fa_blocked_on_orders(self) -> None:
        """B2B без 2FA → 403 на /api/v1/me/orders/."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.B2B, two_factor_enabled=False)

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_b2b_without_2fa_blocked_on_consent(self) -> None:
        """B2B без 2FA → 403 на /api/v1/me/consent/."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.B2B, two_factor_enabled=False)

        response = _client_for(user).post(CONSENT_URL)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_b2b_without_2fa_blocked_on_login_history(self) -> None:
        """B2B без 2FA → 403 на /api/v1/me/login-history/."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.B2B, two_factor_enabled=False)

        response = _client_for(user).get(LOGIN_HISTORY_URL)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_b2b_without_2fa_blocked_on_returns(self) -> None:
        """B2B без 2FA → 403 на /api/v1/me/returns/."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.B2B, two_factor_enabled=False)

        response = _client_for(user).get(RETURNS_URL)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_employee_without_2fa_blocked_on_login_history(self) -> None:
        """EMPLOYEE без 2FA → 403 на /api/v1/me/login-history/."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.EMPLOYEE, two_factor_enabled=False)

        response = _client_for(user).get(LOGIN_HISTORY_URL)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_employee_without_2fa_blocked_on_returns(self) -> None:
        """EMPLOYEE без 2FA → 403 на /api/v1/me/returns/."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.EMPLOYEE, two_factor_enabled=False)

        response = _client_for(user).get(RETURNS_URL)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_b2b_with_2fa_allowed_on_login_history(self) -> None:
        """B2B с 2FA → 200 на /api/v1/me/login-history/."""
        user = UserFactory(is_active=True, is_staff=False)
        self._set_account_type(user, UserProfile.AccountType.B2B, two_factor_enabled=True)

        response = _client_for(user).get(LOGIN_HISTORY_URL)

        assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
class TestMeViewsNoProfileAutoCreate:
    """GET/PATCH/DELETE /api/v1/me/ автоматически создают UserProfile при его отсутствии.

    Пользователи, созданные до появления сигнала post_save (суперпользователь,
    импорт фикстур, ранние сессии), не имеют профиля — запросы не должны
    возвращать 404; вместо этого профиль создаётся на лету.
    """

    def _user_no_profile(self) -> object:
        from django.contrib.auth.models import User as DjangoUser

        user = UserFactory(is_active=True, is_staff=False)
        UserProfile.objects.filter(user=user).delete()
        return DjangoUser.objects.get(pk=user.pk)

    def test_get_no_profile_returns_200_and_creates_profile(self) -> None:
        """GET /api/v1/me/ без профиля → 200; профиль создаётся автоматически."""
        from django.contrib.auth.models import User as DjangoUser

        user = self._user_no_profile()
        assert not UserProfile.objects.filter(user=user).exists()

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_200_OK
        assert UserProfile.objects.filter(user=user).exists()
        created = UserProfile.objects.get(user=user)
        assert created.account_type == UserProfile.AccountType.CUSTOMER

    def test_get_no_profile_staff_creates_admin_profile(self) -> None:
        """GET /api/v1/me/ без профиля для is_staff=True → профиль с account_type=ADMIN."""
        from django.contrib.auth.models import User as DjangoUser

        user = UserFactory(is_active=True, is_staff=True)
        UserProfile.objects.filter(user=user).delete()
        user = DjangoUser.objects.get(pk=user.pk)  # type: ignore[assignment]

        response = _client_for(user).get(ME_URL)

        assert response.status_code == status.HTTP_200_OK
        created = UserProfile.objects.get(user=user)
        assert created.account_type == UserProfile.AccountType.ADMIN

    def test_patch_no_profile_returns_200(self) -> None:
        """PATCH /api/v1/me/ без профиля → 200; профиль создаётся автоматически."""
        user = self._user_no_profile()
        response = _client_for(user).patch(ME_URL, {"phone": "+79991234567"}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert UserProfile.objects.filter(user=user).exists()

    def test_delete_no_profile_returns_200(self) -> None:
        """DELETE /api/v1/me/ без профиля → 200; профиль создаётся и помечается на удаление."""
        user = self._user_no_profile()
        response = _client_for(user).delete(ME_URL)
        assert response.status_code == status.HTTP_200_OK
        profile = UserProfile.objects.get(user=user)
        assert profile.data_deletion_requested is True

    def test_consent_no_profile_returns_200(self) -> None:
        """POST /api/v1/me/consent/ без профиля → 200; профиль создаётся автоматически."""
        user = self._user_no_profile()
        response = _client_for(user).post(CONSENT_URL)
        assert response.status_code == status.HTTP_200_OK
        assert UserProfile.objects.filter(user=user).exists()

    def test_orders_no_profile_returns_200(self) -> None:
        """GET /api/v1/me/orders/ без профиля → 200; пустой список."""
        user = self._user_no_profile()
        assert not UserProfile.objects.filter(user=user).exists()

        response = _client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data == []

    def test_returns_no_profile_returns_200(self) -> None:
        """GET /api/v1/me/returns/ без профиля → 200; пустой список."""
        user = self._user_no_profile()
        assert not UserProfile.objects.filter(user=user).exists()

        response = _client_for(user).get(RETURNS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data == []

    def test_login_history_no_profile_returns_200(self) -> None:
        """GET /api/v1/me/login-history/ без профиля → 200; пустые результаты."""
        user = self._user_no_profile()
        assert not UserProfile.objects.filter(user=user).exists()

        response = _client_for(user).get(LOGIN_HISTORY_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["results"] == []
