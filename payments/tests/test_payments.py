"""Тесты payments/ — SBPMockProvider + PaymentAttempt + SBP-эндпоинты."""

from __future__ import annotations

import uuid
from decimal import Decimal
from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from payments.models import PaymentAttempt
from payments.providers import SBPMockProvider, get_payment_provider

pytestmark = pytest.mark.django_db


def _make_user(django_user_model, username: str = "payuser"):
    return django_user_model.objects.create_user(
        username=username, email=f"{username}@test.com", password="pw"
    )


def _client(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


INIT_URL = "/api/v1/payments/sbp/init/"


# ------------------------------------------------------------------
# PaymentAttempt model
# ------------------------------------------------------------------


class TestPaymentAttemptModel:
    def test_str(self):
        pa = PaymentAttempt(
            attempt_id=uuid.uuid4(),
            amount=Decimal("100"),
            currency="RUB",
        )
        assert "100" in str(pa)
        assert "PENDING" in str(pa)

    def test_default_status_pending(self):
        pa = PaymentAttempt.objects.create(
            attempt_id=uuid.uuid4(),
            amount=Decimal("500"),
        )
        assert pa.status == PaymentAttempt.Status.PENDING
        assert pa.provider == "sbp_mock"
        assert pa.test_mode is True


# ------------------------------------------------------------------
# SBPMockProvider
# ------------------------------------------------------------------


class TestSBPMockProvider:
    def test_init_payment_returns_result(self):
        provider = SBPMockProvider()
        result = provider.init_payment(
            amount=1000.0,
            currency="RUB",
            order_id=42,
            description="Test",
        )
        assert result.provider == "sbp_mock"
        assert result.test_mode is True
        assert "qr.nspk.ru" in result.qr_url
        assert result.attempt_id

    def test_get_status_pending(self):
        provider = SBPMockProvider()
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            amount=Decimal("200"),
            status=PaymentAttempt.Status.PENDING,
        )
        result = provider.get_status(str(attempt_id))
        assert result.status == "PENDING"

    def test_get_status_completed(self):
        provider = SBPMockProvider()
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            amount=Decimal("200"),
            status=PaymentAttempt.Status.COMPLETED,
        )
        result = provider.get_status(str(attempt_id))
        assert result.status == "COMPLETED"
        assert "не списаны" in result.message

    def test_get_status_not_found(self):
        provider = SBPMockProvider()
        result = provider.get_status(str(uuid.uuid4()))
        assert result.status == "NOT_FOUND"

    def test_name_and_test_mode(self):
        p = SBPMockProvider()
        assert p.name == "sbp_mock"
        assert p.test_mode is True


# ------------------------------------------------------------------
# get_payment_provider factory
# ------------------------------------------------------------------


class TestGetPaymentProvider:
    def test_returns_sbp_mock(self):
        provider = get_payment_provider()
        assert isinstance(provider, SBPMockProvider)

    def test_unknown_provider_raises(self):
        from electronics_network.config import app_settings as real_settings

        with patch.object(real_settings, "payment_provider", "unknown_provider"):
            with pytest.raises(ValueError, match="unknown_provider"):
                get_payment_provider()


# ------------------------------------------------------------------
# SBPInitView
# ------------------------------------------------------------------


class TestSBPInitView:
    def test_unauthenticated_401(self):
        r = APIClient().post(INIT_URL, {"amount": 100}, format="json")
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_creates_attempt(self, django_user_model):
        user = _make_user(django_user_model, "init1")
        r = _client(user).post(
            INIT_URL,
            {"amount": "500.00", "currency": "RUB"},
            format="json",
        )
        assert r.status_code == status.HTTP_201_CREATED
        assert "attempt_id" in r.data
        assert "qr_url" in r.data
        assert r.data["test_mode"] is True
        assert PaymentAttempt.objects.count() == 1
        pa = PaymentAttempt.objects.first()
        assert pa.user == user

    def test_creates_attempt_with_own_order(self, django_user_model):
        from decimal import Decimal

        from network.models import NetworkNode, Order

        user = _make_user(django_user_model, "init_ord")
        node = NetworkNode.objects.create(
            name="Init Node",
            node_type="FACTORY",
            email="initnode@test.com",
            country="Россия",
            city="Москва",
            street="Ленина",
            house_number="1",
            supplier=None,
        )
        order = Order.objects.create(
            buyer=user,
            seller_node=node,
            status=Order.Status.PENDING,
            total_amount=Decimal("500"),
        )
        r = _client(user).post(
            INIT_URL,
            {"order_id": order.pk, "amount": "500.00", "currency": "RUB"},
            format="json",
        )
        assert r.status_code == status.HTTP_201_CREATED
        assert PaymentAttempt.objects.filter(order_id=order.pk).exists()

    def test_order_id_other_user_400(self, django_user_model):
        """IDOR: cannot link a payment to another user's order."""
        from decimal import Decimal

        from network.models import NetworkNode, Order

        owner = _make_user(django_user_model, "idor_owner")
        attacker = _make_user(django_user_model, "idor_attacker")
        node = NetworkNode.objects.create(
            name="IDOR Node",
            node_type="FACTORY",
            email="idor@test.com",
            country="Россия",
            city="Москва",
            street="Тест",
            house_number="1",
            supplier=None,
        )
        other_order = Order.objects.create(
            buyer=owner,
            seller_node=node,
            status=Order.Status.PENDING,
            total_amount=Decimal("500"),
        )
        r = _client(attacker).post(
            INIT_URL,
            {"order_id": other_order.pk, "amount": "500.00", "currency": "RUB"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST
        assert "не принадлежит" in str(r.data)

    def test_invalid_amount_400(self, django_user_model):
        user = _make_user(django_user_model, "init2")
        r = _client(user).post(INIT_URL, {"amount": "-1"}, format="json")
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    def test_no_order_id_ok(self, django_user_model):
        user = _make_user(django_user_model, "init3")
        r = _client(user).post(INIT_URL, {"amount": "100"}, format="json")
        assert r.status_code == status.HTTP_201_CREATED
        pa = PaymentAttempt.objects.first()
        assert pa.order_id is None

    def test_response_has_provider_and_currency(self, django_user_model):
        user = _make_user(django_user_model, "init4")
        r = _client(user).post(INIT_URL, {"amount": "300", "currency": "RUB"}, format="json")
        assert r.status_code == status.HTTP_201_CREATED
        assert r.data["provider"] == "sbp_mock"
        assert r.data["currency"] == "RUB"


# ------------------------------------------------------------------
# SBPConfirmView
# ------------------------------------------------------------------


class TestSBPConfirmView:
    def test_confirm_changes_status_to_completed(self, django_user_model):
        user = _make_user(django_user_model, "conf1")
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            user=user,
            amount=Decimal("100"),
            status=PaymentAttempt.Status.PENDING,
        )
        r = _client(user).post(f"/api/v1/payments/sbp/{attempt_id}/confirm/")
        assert r.status_code == status.HTTP_200_OK
        assert r.data["status"] == "COMPLETED"
        assert PaymentAttempt.objects.get(attempt_id=attempt_id).status == "COMPLETED"

    def test_confirm_nonexistent_404(self, django_user_model):
        user = _make_user(django_user_model, "conf2")
        r = _client(user).post(f"/api/v1/payments/sbp/{uuid.uuid4()}/confirm/")
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_confirm_already_completed_idempotent(self, django_user_model):
        user = _make_user(django_user_model, "conf3")
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            user=user,
            amount=Decimal("100"),
            status=PaymentAttempt.Status.COMPLETED,
        )
        r = _client(user).post(f"/api/v1/payments/sbp/{attempt_id}/confirm/")
        assert r.status_code == status.HTTP_200_OK
        assert r.data["status"] == "COMPLETED"

    def test_confirm_foreign_attempt_403(self, django_user_model):
        owner = _make_user(django_user_model, "conf_owner")
        other = _make_user(django_user_model, "conf_other")
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            user=owner,
            amount=Decimal("100"),
            status=PaymentAttempt.Status.PENDING,
        )
        r = _client(other).post(f"/api/v1/payments/sbp/{attempt_id}/confirm/")
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_confirm_legacy_no_user_allowed(self, django_user_model):
        """Legacy attempts with user=None are accessible to any authenticated user."""
        user = _make_user(django_user_model, "conf_legacy")
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            user=None,
            amount=Decimal("100"),
            status=PaymentAttempt.Status.PENDING,
        )
        r = _client(user).post(f"/api/v1/payments/sbp/{attempt_id}/confirm/")
        assert r.status_code == status.HTTP_200_OK

    def test_confirm_transitions_order_to_confirmed(self, django_user_model):
        """On successful confirm, the linked Order must become CONFIRMED."""
        from network.models import NetworkNode, Order

        user = _make_user(django_user_model, "conf_order")
        node = NetworkNode.objects.create(
            name="Test Factory",
            node_type="FACTORY",
            email="factory@test.com",
            country="Россия",
            city="Москва",
            street="Промышленная",
            house_number="1",
            supplier=None,
        )
        order = Order.objects.create(
            buyer=user,
            seller_node=node,
            status=Order.Status.PENDING,
            total_amount=Decimal("100"),
        )
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            user=user,
            order_id=order.pk,
            amount=Decimal("100"),
            status=PaymentAttempt.Status.PENDING,
        )
        r = _client(user).post(f"/api/v1/payments/sbp/{attempt_id}/confirm/")
        assert r.status_code == status.HTTP_200_OK
        order.refresh_from_db()
        assert order.status == Order.Status.CONFIRMED


# ------------------------------------------------------------------
# SBPStatusView
# ------------------------------------------------------------------


class TestSBPStatusView:
    def test_status_pending(self, django_user_model):
        user = _make_user(django_user_model, "stat1")
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            user=user,
            amount=Decimal("100"),
            status=PaymentAttempt.Status.PENDING,
        )
        r = _client(user).get(f"/api/v1/payments/sbp/{attempt_id}/status/")
        assert r.status_code == status.HTTP_200_OK
        assert r.data["status"] == "PENDING"
        assert r.data["test_banner"] == ""

    def test_status_completed_has_banner(self, django_user_model):
        user = _make_user(django_user_model, "stat2")
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            user=user,
            amount=Decimal("100"),
            status=PaymentAttempt.Status.COMPLETED,
        )
        r = _client(user).get(f"/api/v1/payments/sbp/{attempt_id}/status/")
        assert r.status_code == status.HTTP_200_OK
        assert "не списаны" in r.data["test_banner"]

    def test_status_not_found_404(self, django_user_model):
        user = _make_user(django_user_model, "stat3")
        r = _client(user).get(f"/api/v1/payments/sbp/{uuid.uuid4()}/status/")
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_unauthenticated_401(self):
        r = APIClient().get(f"/api/v1/payments/sbp/{uuid.uuid4()}/status/")
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_status_foreign_attempt_403(self, django_user_model):
        owner = _make_user(django_user_model, "stat_owner")
        other = _make_user(django_user_model, "stat_other")
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            user=owner,
            amount=Decimal("100"),
            status=PaymentAttempt.Status.PENDING,
        )
        r = _client(other).get(f"/api/v1/payments/sbp/{attempt_id}/status/")
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_staff_can_access_any_attempt(self, django_user_model):
        owner = _make_user(django_user_model, "stat_owner2")
        staff = django_user_model.objects.create_user(
            username="staffuser", email="staff@test.com", password="pw", is_staff=True
        )
        attempt_id = uuid.uuid4()
        PaymentAttempt.objects.create(
            attempt_id=attempt_id,
            user=owner,
            amount=Decimal("100"),
            status=PaymentAttempt.Status.PENDING,
        )
        r = _client(staff).get(f"/api/v1/payments/sbp/{attempt_id}/status/")
        assert r.status_code == status.HTTP_200_OK
