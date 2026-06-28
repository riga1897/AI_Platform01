"""
Тесты эндпоинтов управления ценовыми тирами B2B-клиентов.

GET  /api/v1/b2b/clients/               — список B2B-организаций для поставщика
PATCH /api/v1/b2b/clients/<org_id>/set-tier/ — изменение тира

Проверяют:
- Доступ EMPLOYEE/ADMIN (200), B2B → 403, CUSTOMER → 403, anon → 401
- ADMIN видит все организации
- EMPLOYEE видит все организации
- Корректные поля (price_tier, discount_percent, members_count)
- Успешное изменение тира PATCH
- Недопустимое значение тира → 400
- Несуществующая организация → 404
- После смены тира get_b2b_price() возвращает новое значение
- B2B-пользователь не может изменить свой тир (403)
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from django.contrib.auth.models import User

from network.models import Organization, PriceTierChangeLog, UserProfile
from network.services.b2b_pricing import get_b2b_price
from network.tests.factories import (
    FactoryNodeFactory,
    OrganizationFactory,
    ProductFactory,
    UserFactory,
)

B2B_CLIENTS_URL = "/api/v1/b2b/clients/"


def _set_tier_url(org_id: int) -> str:
    return f"/api/v1/b2b/clients/{org_id}/set-tier/"


def make_employee(is_staff: bool = False) -> User:
    user = UserFactory(is_active=True, is_staff=is_staff)
    if not is_staff:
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


@pytest.mark.django_db
class TestB2BClientListPermissions:
    """Проверка прав доступа к GET /api/v1/b2b/clients/."""

    def test_anonymous_gets_401(self) -> None:
        client = APIClient()
        response = client.get(B2B_CLIENTS_URL)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_customer_gets_403(self) -> None:
        user = make_customer()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(B2B_CLIENTS_URL)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_b2b_user_gets_403(self) -> None:
        org = OrganizationFactory()
        user = make_b2b(org)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(B2B_CLIENTS_URL)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_employee_gets_200(self) -> None:
        user = make_employee()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(B2B_CLIENTS_URL)
        assert response.status_code == status.HTTP_200_OK

    def test_admin_staff_gets_200(self) -> None:
        user = make_employee(is_staff=True)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(B2B_CLIENTS_URL)
        assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
class TestB2BClientListData:
    """Проверка данных, возвращаемых GET /api/v1/b2b/clients/."""

    def setup_method(self) -> None:
        self.client = APIClient()
        self.employee = make_employee()
        self.client.force_authenticate(user=self.employee)

    def test_returns_list_of_organizations(self) -> None:
        OrganizationFactory(inn="1111111111")
        OrganizationFactory(inn="2222222222")
        response = self.client.get(B2B_CLIENTS_URL)
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data["results"]) == 2

    def test_response_is_paginated(self) -> None:
        OrganizationFactory(inn="3000000000")
        response = self.client.get(B2B_CLIENTS_URL)
        assert response.status_code == status.HTTP_200_OK
        assert "count" in response.data
        assert "next" in response.data
        assert "previous" in response.data
        assert "results" in response.data

    def test_response_contains_required_fields(self) -> None:
        OrganizationFactory(inn="3333333333")
        response = self.client.get(B2B_CLIENTS_URL)
        assert response.status_code == status.HTTP_200_OK
        item = response.data["results"][0]
        assert "id" in item
        assert "name" in item
        assert "inn" in item
        assert "price_tier" in item
        assert "price_tier_display" in item
        assert "discount_percent" in item
        assert "members_count" in item
        assert "is_active" in item

    def test_discount_percent_for_retail_tier(self) -> None:
        org = OrganizationFactory(inn="4444444444")
        org.price_tier = Organization.PriceTier.RETAIL
        org.save()
        response = self.client.get(B2B_CLIENTS_URL)
        item = next(x for x in response.data["results"] if x["id"] == org.pk)
        assert item["discount_percent"] == 0

    def test_discount_percent_for_bronze_tier(self) -> None:
        org = OrganizationFactory(inn="5555555555")
        org.price_tier = Organization.PriceTier.BRONZE
        org.save()
        response = self.client.get(B2B_CLIENTS_URL)
        item = next(x for x in response.data["results"] if x["id"] == org.pk)
        assert item["discount_percent"] == 5

    def test_discount_percent_for_silver_tier(self) -> None:
        org = OrganizationFactory(inn="6666666666")
        org.price_tier = Organization.PriceTier.SILVER
        org.save()
        response = self.client.get(B2B_CLIENTS_URL)
        item = next(x for x in response.data["results"] if x["id"] == org.pk)
        assert item["discount_percent"] == 10

    def test_discount_percent_for_gold_tier(self) -> None:
        org = OrganizationFactory(inn="7777777777")
        org.price_tier = Organization.PriceTier.GOLD
        org.save()
        response = self.client.get(B2B_CLIENTS_URL)
        item = next(x for x in response.data["results"] if x["id"] == org.pk)
        assert item["discount_percent"] == 15

    def test_members_count_reflects_b2b_users(self) -> None:
        org = OrganizationFactory(inn="8888888888")
        make_b2b(org)
        make_b2b(org)
        response = self.client.get(B2B_CLIENTS_URL)
        item = next(x for x in response.data["results"] if x["id"] == org.pk)
        assert item["members_count"] == 2

    def test_members_count_does_not_count_employee_type(self) -> None:
        """EMPLOYEE-тип в организации не считается как B2B-член."""
        org = OrganizationFactory(inn="9000000000")
        emp = UserFactory(is_active=True, is_staff=False)
        profile = emp.profile
        profile.account_type = UserProfile.AccountType.EMPLOYEE
        profile.organization = org
        profile.save()
        response = self.client.get(B2B_CLIENTS_URL)
        item = next(x for x in response.data["results"] if x["id"] == org.pk)
        assert item["members_count"] == 0

    def test_empty_list_when_no_organizations(self) -> None:
        response = self.client.get(B2B_CLIENTS_URL)
        assert response.status_code == status.HTTP_200_OK
        assert response.data["results"] == []
        assert response.data["count"] == 0

    def test_pagination_page_size_param(self) -> None:
        for i in range(5):
            OrganizationFactory(inn=f"111000{i:04d}")
        response = self.client.get(B2B_CLIENTS_URL, {"page_size": "3"})
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 5
        assert len(response.data["results"]) == 3
        assert response.data["next"] is not None

    def test_pagination_second_page(self) -> None:
        for i in range(5):
            OrganizationFactory(inn=f"222000{i:04d}")
        response = self.client.get(B2B_CLIENTS_URL, {"page_size": "3", "page": "2"})
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data["results"]) == 2
        assert response.data["previous"] is not None


@pytest.mark.django_db
class TestB2BClientSetTierPermissions:
    """Проверка прав доступа к PATCH /api/v1/b2b/clients/<id>/set-tier/."""

    def setup_method(self) -> None:
        self.org = OrganizationFactory()

    def test_anonymous_gets_401(self) -> None:
        client = APIClient()
        response = client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_customer_gets_403(self) -> None:
        user = make_customer()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"})
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_b2b_user_cannot_set_own_tier(self) -> None:
        """B2B-пользователь не может изменить тир своей организации."""
        user = make_b2b(self.org)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"})
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_employee_can_set_tier(self) -> None:
        user = make_employee()
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.patch(_set_tier_url(self.org.pk), {"price_tier": "SILVER"}, format="json")
        assert response.status_code == status.HTTP_200_OK

    def test_admin_staff_can_set_tier(self) -> None:
        user = make_employee(is_staff=True)
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")
        assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
class TestB2BClientSetTierLogic:
    """Проверка бизнес-логики PATCH /api/v1/b2b/clients/<id>/set-tier/."""

    def setup_method(self) -> None:
        self.client = APIClient()
        self.employee = make_employee()
        self.client.force_authenticate(user=self.employee)
        self.org = OrganizationFactory()

    def test_set_tier_updates_price_tier_in_db(self) -> None:
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "SILVER"}, format="json")
        self.org.refresh_from_db()
        assert self.org.price_tier == Organization.PriceTier.SILVER

    def test_set_tier_returns_updated_data(self) -> None:
        response = self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["price_tier"] == "GOLD"
        assert response.data["discount_percent"] == 15

    def test_invalid_tier_value_returns_400(self) -> None:
        response = self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "PLATINUM"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_nonexistent_org_returns_404(self) -> None:
        response = self.client.patch(_set_tier_url(99999), {"price_tier": "GOLD"}, format="json")
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_missing_price_tier_field_returns_400(self) -> None:
        response = self.client.patch(_set_tier_url(self.org.pk), {}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_all_valid_tiers_can_be_set(self) -> None:
        for tier in ["RETAIL", "BRONZE", "SILVER", "GOLD"]:
            response = self.client.patch(_set_tier_url(self.org.pk), {"price_tier": tier}, format="json")
            assert response.status_code == status.HTTP_200_OK, f"Failed for tier={tier}"
            self.org.refresh_from_db()
            assert self.org.price_tier == tier


@pytest.mark.django_db
class TestB2BClientListFilters:
    """Проверка фильтрации и поиска GET /api/v1/b2b/clients/."""

    def setup_method(self) -> None:
        self.client = APIClient()
        self.employee = make_employee()
        self.client.force_authenticate(user=self.employee)

    def test_search_by_name_returns_matching_orgs(self) -> None:
        OrganizationFactory(name="Альфа Трейд", inn="1010101010")
        OrganizationFactory(name="Бета Групп", inn="2020202020")
        response = self.client.get(B2B_CLIENTS_URL, {"search": "Альфа"})
        assert response.status_code == 200
        assert len(response.data["results"]) == 1
        assert response.data["results"][0]["name"] == "Альфа Трейд"

    def test_search_is_case_insensitive(self) -> None:
        OrganizationFactory(name="Альфа Трейд", inn="1010101011")
        OrganizationFactory(name="Бета Групп", inn="2020202021")
        response = self.client.get(B2B_CLIENTS_URL, {"search": "альфа"})
        assert response.status_code == 200
        assert len(response.data["results"]) == 1

    def test_search_returns_empty_when_no_match(self) -> None:
        OrganizationFactory(name="Альфа Трейд", inn="1010101012")
        response = self.client.get(B2B_CLIENTS_URL, {"search": "Гамма"})
        assert response.status_code == 200
        assert response.data["results"] == []

    def test_filter_by_price_tier_bronze(self) -> None:
        org_bronze = OrganizationFactory(inn="3030303030")
        org_bronze.price_tier = Organization.PriceTier.BRONZE
        org_bronze.save()
        org_gold = OrganizationFactory(inn="4040404040")
        org_gold.price_tier = Organization.PriceTier.GOLD
        org_gold.save()
        response = self.client.get(B2B_CLIENTS_URL, {"price_tier": "BRONZE"})
        assert response.status_code == 200
        assert all(item["price_tier"] == "BRONZE" for item in response.data["results"])
        ids = [item["id"] for item in response.data["results"]]
        assert org_bronze.pk in ids
        assert org_gold.pk not in ids

    def test_filter_by_price_tier_gold(self) -> None:
        org = OrganizationFactory(inn="5050505050")
        org.price_tier = Organization.PriceTier.GOLD
        org.save()
        OrganizationFactory(inn="6060606060")
        response = self.client.get(B2B_CLIENTS_URL, {"price_tier": "GOLD"})
        assert response.status_code == 200
        assert all(item["price_tier"] == "GOLD" for item in response.data["results"])

    def test_filter_by_invalid_tier_returns_all(self) -> None:
        OrganizationFactory(inn="7070707070")
        OrganizationFactory(inn="8080808080")
        response = self.client.get(B2B_CLIENTS_URL, {"price_tier": "PLATINUM"})
        assert response.status_code == 200
        assert len(response.data["results"]) == 2

    def test_filter_is_active_true(self) -> None:
        active_org = OrganizationFactory(inn="9090909090", is_active=True)
        inactive_org = OrganizationFactory(inn="9191919191", is_active=False)
        response = self.client.get(B2B_CLIENTS_URL, {"is_active": "true"})
        assert response.status_code == 200
        ids = [item["id"] for item in response.data["results"]]
        assert active_org.pk in ids
        assert inactive_org.pk not in ids

    def test_filter_is_active_false(self) -> None:
        OrganizationFactory(inn="9292929292", is_active=True)
        inactive_org = OrganizationFactory(inn="9393939393", is_active=False)
        response = self.client.get(B2B_CLIENTS_URL, {"is_active": "false"})
        assert response.status_code == 200
        ids = [item["id"] for item in response.data["results"]]
        assert inactive_org.pk in ids
        assert all(not item["is_active"] for item in response.data["results"])

    def test_combined_search_and_tier_filter(self) -> None:
        org1 = OrganizationFactory(name="Альфа Бронза", inn="9494949494")
        org1.price_tier = Organization.PriceTier.BRONZE
        org1.save()
        org2 = OrganizationFactory(name="Альфа Голд", inn="9595959595")
        org2.price_tier = Organization.PriceTier.GOLD
        org2.save()
        org3 = OrganizationFactory(name="Бета Бронза", inn="9696969696")
        org3.price_tier = Organization.PriceTier.BRONZE
        org3.save()
        response = self.client.get(B2B_CLIENTS_URL, {"search": "Альфа", "price_tier": "BRONZE"})
        assert response.status_code == 200
        assert len(response.data["results"]) == 1
        assert response.data["results"][0]["id"] == org1.pk

    def test_no_filter_returns_all_orgs(self) -> None:
        OrganizationFactory(inn="9797979797")
        OrganizationFactory(inn="9898989898")
        OrganizationFactory(inn="9999999999")
        response = self.client.get(B2B_CLIENTS_URL)
        assert response.status_code == 200
        assert len(response.data["results"]) == 3


@pytest.mark.django_db
class TestB2BPriceAfterTierChange:
    """Проверка что get_b2b_price() отражает новый тир после смены."""

    def test_get_b2b_price_returns_new_price_after_tier_change(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(network_node=node, price=Decimal("1000.00"))
        org = OrganizationFactory()
        org.price_tier = Organization.PriceTier.RETAIL
        org.save()

        assert get_b2b_price(product, org) == Decimal("1000.00")

        employee = make_employee(is_staff=True)
        client = APIClient()
        client.force_authenticate(user=employee)
        client.patch(_set_tier_url(org.pk), {"price_tier": "GOLD"}, format="json")

        org.refresh_from_db()
        assert get_b2b_price(product, org) == Decimal("850.00")

    def test_price_tier_change_cascade_to_b2b_price(self) -> None:
        """Полный цикл: RETAIL → SILVER → BRONZE → цены меняются корректно."""
        node = FactoryNodeFactory()
        product = ProductFactory(network_node=node, price=Decimal("2000.00"))
        org = OrganizationFactory()
        org.price_tier = Organization.PriceTier.RETAIL
        org.save()

        employee = make_employee(is_staff=True)
        client = APIClient()
        client.force_authenticate(user=employee)

        client.patch(_set_tier_url(org.pk), {"price_tier": "SILVER"}, format="json")
        org.refresh_from_db()
        assert get_b2b_price(product, org) == Decimal("1800.00")

        client.patch(_set_tier_url(org.pk), {"price_tier": "BRONZE"}, format="json")
        org.refresh_from_db()
        assert get_b2b_price(product, org) == Decimal("1900.00")


@pytest.mark.django_db
class TestB2BTierChangeNotifications:
    """Проверка диспетчеризации Celery-задачи при смене ценового тира B2B-организации."""

    def setup_method(self) -> None:
        self.api_client = APIClient()
        self.employee = make_employee(is_staff=True)
        self.api_client.force_authenticate(user=self.employee)
        self.org = OrganizationFactory()

    def test_tier_change_dispatches_celery_task(self) -> None:
        """При смене тира диспетчеризуется Celery-задача."""
        with patch("network.tasks.send_b2b_tier_change_notifications_task.delay") as mock_delay:
            self.api_client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")

        mock_delay.assert_called_once_with(self.org.pk, "RETAIL", "GOLD")

    def test_task_dispatched_with_correct_tiers(self) -> None:
        """Celery-задача получает корректные старый и новый тиры."""
        self.org.price_tier = Organization.PriceTier.BRONZE
        self.org.save()

        with patch("network.tasks.send_b2b_tier_change_notifications_task.delay") as mock_delay:
            self.api_client.patch(_set_tier_url(self.org.pk), {"price_tier": "SILVER"}, format="json")

        mock_delay.assert_called_once_with(self.org.pk, "BRONZE", "SILVER")

    def test_task_not_dispatched_when_tier_unchanged(self) -> None:
        """Если тир не изменился — задача не диспетчеризуется."""
        self.org.price_tier = Organization.PriceTier.SILVER
        self.org.save()

        with patch("network.tasks.send_b2b_tier_change_notifications_task.delay") as mock_delay:
            self.api_client.patch(_set_tier_url(self.org.pk), {"price_tier": "SILVER"}, format="json")

        mock_delay.assert_not_called()

    def test_api_response_is_200_regardless_of_member_count(self) -> None:
        """API возвращает 200, независимо от количества B2B-участников."""
        make_b2b(self.org)
        make_b2b(self.org)
        make_b2b(self.org)

        with patch("network.tasks.send_b2b_tier_change_notifications_task.delay"):
            response = self.api_client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")

        assert response.status_code == status.HTTP_200_OK

    def test_fallback_to_sync_when_broker_unavailable(self) -> None:
        """Если broker недоступен — fallback к синхронной отправке, API отвечает 200."""
        make_b2b(self.org)

        with patch(
            "network.tasks.send_b2b_tier_change_notifications_task.delay",
            side_effect=Exception("broker down"),
        ):
            with patch("network.services.b2b_tier_notifications.notify_b2b_tier_change") as mock_notify:
                response = self.api_client.patch(
                    _set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json"
                )

        assert response.status_code == status.HTTP_200_OK
        mock_notify.assert_called_once_with(self.org, "RETAIL", "GOLD")

    def test_fallback_sync_not_triggered_when_broker_ok(self) -> None:
        """При успешном .delay() синхронный fallback не вызывается."""
        make_b2b(self.org)

        with patch("network.tasks.send_b2b_tier_change_notifications_task.delay"):
            with patch("network.services.b2b_tier_notifications.notify_b2b_tier_change") as mock_notify:
                self.api_client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")

        mock_notify.assert_not_called()

    def test_notify_b2b_tier_change_returns_sent_count(self) -> None:
        """notify_b2b_tier_change возвращает количество отправленных писем."""
        from network.services.b2b_tier_notifications import notify_b2b_tier_change

        make_b2b(self.org)
        make_b2b(self.org)

        with patch("network.services.b2b_tier_notifications.send_mail"):
            count = notify_b2b_tier_change(self.org, "RETAIL", "GOLD")

        assert count == 2

    def test_notify_skips_members_without_email(self) -> None:
        """Пользователи без email не получают письмо, но не вызывают ошибку."""
        from network.services.b2b_tier_notifications import notify_b2b_tier_change

        user = UserFactory(is_active=True, is_staff=False, email="")
        profile = user.profile
        profile.account_type = UserProfile.AccountType.B2B
        profile.organization = self.org
        profile.save()

        with patch("network.services.b2b_tier_notifications.send_mail") as mock_send:
            count = notify_b2b_tier_change(self.org, "RETAIL", "GOLD")

        mock_send.assert_not_called()
        assert count == 0

    def test_inactive_b2b_members_do_not_receive_notifications(self) -> None:
        """Неактивные B2B-пользователи не получают письмо при смене тира."""
        from network.services.b2b_tier_notifications import notify_b2b_tier_change

        inactive_user = UserFactory(is_active=False, is_staff=False)
        profile = inactive_user.profile
        profile.account_type = UserProfile.AccountType.B2B
        profile.organization = self.org
        profile.save()

        active_user = make_b2b(self.org)

        with patch("network.services.b2b_tier_notifications.send_mail") as mock_send:
            count = notify_b2b_tier_change(self.org, "RETAIL", "GOLD")

        assert count == 1
        recipient_list = mock_send.call_args[1].get("recipient_list") or mock_send.call_args[0][3]
        assert inactive_user.email not in recipient_list
        assert active_user.email in recipient_list

    def test_notify_email_subject_contains_old_and_new_tier(self) -> None:
        """Тема письма содержит старый и новый тир."""
        from network.services.b2b_tier_notifications import notify_b2b_tier_change

        self.org.price_tier = Organization.PriceTier.BRONZE
        self.org.save()
        make_b2b(self.org)

        with patch("network.services.b2b_tier_notifications.send_mail") as mock_send:
            notify_b2b_tier_change(self.org, "BRONZE", "GOLD")

        assert mock_send.call_count == 1
        call_kwargs = mock_send.call_args
        subject = call_kwargs[1].get("subject") or call_kwargs[0][0]
        assert "Бронза" in subject
        assert "Золото" in subject

    def test_notify_email_body_contains_org_name_and_discount(self) -> None:
        """Тело письма содержит название организации и процент скидки."""
        from network.services.b2b_tier_notifications import notify_b2b_tier_change

        make_b2b(self.org)

        with patch("network.services.b2b_tier_notifications.send_mail") as mock_send:
            notify_b2b_tier_change(self.org, "RETAIL", "SILVER")

        assert mock_send.call_count == 1
        message = mock_send.call_args[1].get("message") or mock_send.call_args[0][1]
        assert self.org.name in message
        assert "10%" in message

    def test_notify_email_sent_to_correct_recipient(self) -> None:
        """Письмо отправляется на адрес электронной почты B2B-пользователя."""
        from network.services.b2b_tier_notifications import notify_b2b_tier_change

        b2b_user = make_b2b(self.org)

        with patch("network.services.b2b_tier_notifications.send_mail") as mock_send:
            notify_b2b_tier_change(self.org, "RETAIL", "GOLD")

        assert mock_send.call_count == 1
        recipient_list = mock_send.call_args[1].get("recipient_list") or mock_send.call_args[0][3]
        assert b2b_user.email in recipient_list


@pytest.mark.django_db
class TestSendB2BTierChangeNotificationsTask:
    """Unit-тесты Celery-задачи send_b2b_tier_change_notifications_task."""

    def setup_method(self) -> None:
        self.org = OrganizationFactory()

    def test_task_calls_notify_for_existing_org(self) -> None:
        """Задача вызывает notify_b2b_tier_change для существующей организации."""
        from network.tasks import send_b2b_tier_change_notifications_task

        with patch("network.services.b2b_tier_notifications.notify_b2b_tier_change") as mock_notify:
            mock_notify.return_value = 2
            result = send_b2b_tier_change_notifications_task(self.org.pk, "RETAIL", "GOLD")

        mock_notify.assert_called_once_with(self.org, "RETAIL", "GOLD")
        assert result["status"] == "ok"
        assert result["sent"] == 2
        assert result["org_pk"] == self.org.pk

    def test_task_returns_org_not_found_for_missing_org(self) -> None:
        """Задача возвращает org_not_found если организация удалена."""
        from network.tasks import send_b2b_tier_change_notifications_task

        result = send_b2b_tier_change_notifications_task(99999, "RETAIL", "GOLD")

        assert result["status"] == "org_not_found"
        assert result["sent"] == 0

    def test_task_sends_emails_via_service(self) -> None:
        """Задача фактически отправляет письма через сервис."""
        from network.tasks import send_b2b_tier_change_notifications_task

        employee = make_employee(is_staff=True)
        b2b_user = make_b2b(self.org)

        with patch("network.services.b2b_tier_notifications.send_mail") as mock_send:
            result = send_b2b_tier_change_notifications_task(self.org.pk, "RETAIL", "GOLD")

        assert result["status"] == "ok"
        assert result["sent"] == 1
        recipient_list = mock_send.call_args[1].get("recipient_list") or mock_send.call_args[0][3]
        assert b2b_user.email in recipient_list

def _tier_history_url(org_id: int) -> str:
    return f"/api/v1/b2b/clients/{org_id}/tier-history/"


@pytest.mark.django_db
class TestB2BTierChangeLog:
    """
    Проверка создания записей PriceTierChangeLog при смене тира
    и эндпоинта GET /api/v1/b2b/clients/<org_id>/tier-history/.

    Проверяют:
    - PATCH set-tier создаёт запись в PriceTierChangeLog
    - Запись содержит корректные old_tier, new_tier и changed_by
    - История доступна EMPLOYEE/ADMIN (200) и закрыта для остальных (403/401)
    - Эндпоинт возвращает записи в порядке убывания даты (новые сначала)
    - 404 при несуществующей организации
    """

    def setup_method(self) -> None:
        self.employee = make_employee()
        self.client = APIClient()
        self.client.force_authenticate(user=self.employee)
        self.org = OrganizationFactory()

    def test_patch_set_tier_creates_log_entry(self) -> None:
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")
        assert PriceTierChangeLog.objects.filter(organization=self.org).count() == 1

    def test_log_entry_records_old_tier(self) -> None:
        self.org.price_tier = Organization.PriceTier.RETAIL
        self.org.save()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "SILVER"}, format="json")
        log = PriceTierChangeLog.objects.get(organization=self.org)
        assert log.old_tier == Organization.PriceTier.RETAIL

    def test_log_entry_records_new_tier(self) -> None:
        self.org.price_tier = Organization.PriceTier.RETAIL
        self.org.save()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "BRONZE"}, format="json")
        log = PriceTierChangeLog.objects.get(organization=self.org)
        assert log.new_tier == Organization.PriceTier.BRONZE

    def test_log_entry_records_changed_by(self) -> None:
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")
        log = PriceTierChangeLog.objects.get(organization=self.org)
        assert log.changed_by == self.employee

    def test_log_also_created_when_tier_unchanged(self) -> None:
        self.org.price_tier = Organization.PriceTier.SILVER
        self.org.save()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "SILVER"}, format="json")
        assert PriceTierChangeLog.objects.filter(organization=self.org).count() == 1

    def test_multiple_patches_create_multiple_log_entries(self) -> None:
        for tier in ["BRONZE", "SILVER", "GOLD"]:
            self.client.patch(_set_tier_url(self.org.pk), {"price_tier": tier}, format="json")
        assert PriceTierChangeLog.objects.filter(organization=self.org).count() == 3

    def test_history_endpoint_employee_gets_200(self) -> None:
        response = self.client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK

    def test_history_endpoint_anonymous_gets_401(self) -> None:
        anon = APIClient()
        response = anon.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_history_endpoint_b2b_user_gets_403(self) -> None:
        b2b_user = make_b2b(self.org)
        b2b_client = APIClient()
        b2b_client.force_authenticate(user=b2b_user)
        response = b2b_client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_history_endpoint_nonexistent_org_returns_404(self) -> None:
        response = self.client.get(_tier_history_url(99999))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_history_endpoint_empty_when_no_changes(self) -> None:
        response = self.client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 0
        assert response.data["results"] == []

    def test_history_endpoint_returns_log_after_patch(self) -> None:
        self.org.price_tier = Organization.PriceTier.RETAIL
        self.org.save()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")
        response = self.client.get(_tier_history_url(self.org.pk))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 1
        entry = response.data["results"][0]
        assert entry["old_tier"] == "RETAIL"
        assert entry["new_tier"] == "GOLD"
        assert entry["changed_by"] == self.employee.username
        assert "changed_at" in entry
        assert "old_tier_display" in entry
        assert "new_tier_display" in entry

    def test_history_endpoint_ordered_newest_first(self) -> None:
        self.org.price_tier = Organization.PriceTier.RETAIL
        self.org.save()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "BRONZE"}, format="json")
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "SILVER"}, format="json")
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")
        response = self.client.get(_tier_history_url(self.org.pk))
        results = response.data["results"]
        assert len(results) == 3
        assert results[0]["new_tier"] == "GOLD"
        assert results[1]["new_tier"] == "SILVER"
        assert results[2]["new_tier"] == "BRONZE"

    def test_history_isolated_per_organization(self) -> None:
        other_org = OrganizationFactory()
        self.client.patch(_set_tier_url(self.org.pk), {"price_tier": "GOLD"}, format="json")
        self.client.patch(_set_tier_url(other_org.pk), {"price_tier": "BRONZE"}, format="json")
        response = self.client.get(_tier_history_url(self.org.pk))
        assert response.data["count"] == 1
        assert response.data["results"][0]["new_tier"] == "GOLD"
