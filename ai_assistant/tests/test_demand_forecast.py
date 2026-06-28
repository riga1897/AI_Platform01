"""
Contract tests for POST /api/v1/ai/demand-forecast/

These tests verify that the request payload accepted by the backend matches
what the frontend sends.  A mismatch like sending ``nodeId`` instead of
``node_id``, or an unrecognised period string, would otherwise fail silently.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.providers.base import LLMResponse
from network.tests.factories import RetailNetworkFactory

pytestmark = pytest.mark.django_db

_URL_NAME = "ai-demand-forecast"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _llm_mock(content: str = "Прогноз: ожидается рост спроса.") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(
        content=content,
        tokens_input=15,
        tokens_output=30,
    )
    return provider


def _make_employee(django_user_model, username: str):
    """Create an employee user (is_staff=True passes IsActiveEmployee)."""
    return django_user_model.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="pw",
        is_staff=True,
    )


def _make_customer(django_user_model, username: str):
    """Create a plain customer (is_staff=False, default CUSTOMER profile)."""
    return django_user_model.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="pw",
        is_staff=False,
    )


def _authed_client(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


# ---------------------------------------------------------------------------
# Authentication guard
# ---------------------------------------------------------------------------


class TestDemandForecastAuth:
    def test_unauthenticated_returns_401(self):
        node = RetailNetworkFactory()
        url = reverse(_URL_NAME)
        response = APIClient().post(
            url, data={"node_id": node.pk, "period": "month"}, format="json"
        )
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


# ---------------------------------------------------------------------------
# Permission guard
# ---------------------------------------------------------------------------


class TestDemandForecastPermissions:
    def test_non_employee_returns_403(self, django_user_model):
        """A plain CUSTOMER (is_staff=False) must be denied with 403."""
        node = RetailNetworkFactory()
        customer = _make_customer(django_user_model, "df_customer")
        url = reverse(_URL_NAME)
        response = _authed_client(customer).post(
            url, data={"node_id": node.pk, "period": "month"}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN


# ---------------------------------------------------------------------------
# Valid requests — 200 OK
# ---------------------------------------------------------------------------


class TestDemandForecastValidRequests:
    def test_valid_payload_returns_200(self, django_user_model):
        """Employee + valid node_id + valid period → 200 with forecast."""
        employee = _make_employee(django_user_model, "df_ok")
        node = RetailNetworkFactory(name="Тестовый узел", city="Москва")
        url = reverse(_URL_NAME)
        with patch(
            "ai_assistant.views_b2b.get_llm_provider",
            return_value=_llm_mock("Прогноз: стабильный спрос."),
        ):
            response = _authed_client(employee).post(
                url, data={"node_id": node.pk, "period": "month"}, format="json"
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["forecast"] == "Прогноз: стабильный спрос."
        assert response.data["node_id"] == node.pk
        assert response.data["period"] == "month"
        assert "provider" in response.data
        assert "latency_ms" in response.data

    def test_period_week_returns_200(self, django_user_model):
        """period=week is a valid choice."""
        employee = _make_employee(django_user_model, "df_week")
        node = RetailNetworkFactory()
        url = reverse(_URL_NAME)
        with patch(
            "ai_assistant.views_b2b.get_llm_provider",
            return_value=_llm_mock(),
        ):
            response = _authed_client(employee).post(
                url, data={"node_id": node.pk, "period": "week"}, format="json"
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["period"] == "week"

    def test_period_quarter_returns_200(self, django_user_model):
        """period=quarter is a valid choice."""
        employee = _make_employee(django_user_model, "df_quarter")
        node = RetailNetworkFactory()
        url = reverse(_URL_NAME)
        with patch(
            "ai_assistant.views_b2b.get_llm_provider",
            return_value=_llm_mock(),
        ):
            response = _authed_client(employee).post(
                url, data={"node_id": node.pk, "period": "quarter"}, format="json"
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["period"] == "quarter"


# ---------------------------------------------------------------------------
# Field-name contract — catches frontend/backend mismatches
# ---------------------------------------------------------------------------


class TestDemandForecastFieldContract:
    """
    Verify that the API rejects payloads with wrong field names.

    The canonical fields are ``node_id`` (snake_case) and ``period``.
    If the frontend ever sends ``nodeId`` (camelCase), DRF silently ignores
    the unknown key, leaving ``node_id`` missing → 400.
    """

    def test_camelcase_node_id_returns_400(self, django_user_model):
        """
        Sending ``nodeId`` instead of ``node_id`` must return 400.

        DRF ignores the unknown camelCase key, so ``node_id`` stays missing
        and validation fails with a required-field error.
        """
        employee = _make_employee(django_user_model, "df_camel")
        url = reverse(_URL_NAME)
        payload = {"nodeId": 1, "period": "month"}
        response = _authed_client(employee).post(url, data=payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "node_id" in response.data, (
            "Expected a validation error on `node_id` when `nodeId` is sent instead"
        )
        error_messages = [str(e) for e in response.data["node_id"]]
        assert any("required" in msg.lower() or "обязател" in msg.lower() for msg in error_messages), (
            f"Expected a 'required' validation message on `node_id`, got: {error_messages}"
        )


# ---------------------------------------------------------------------------
# Invalid requests — 400 Bad Request
# ---------------------------------------------------------------------------


class TestDemandForecastInvalidRequests:
    def test_missing_node_id_returns_400(self, django_user_model):
        """Omitting node_id entirely must return 400."""
        employee = _make_employee(django_user_model, "df_no_node")
        url = reverse(_URL_NAME)
        response = _authed_client(employee).post(
            url, data={"period": "month"}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "node_id" in response.data

    def test_invalid_period_returns_400(self, django_user_model):
        """An unrecognised period value must return 400."""
        employee = _make_employee(django_user_model, "df_bad_period")
        node = RetailNetworkFactory()
        url = reverse(_URL_NAME)
        response = _authed_client(employee).post(
            url, data={"node_id": node.pk, "period": "year"}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "period" in response.data


# ---------------------------------------------------------------------------
# 404 — node not found
# ---------------------------------------------------------------------------


class TestDemandForecastNotFound:
    def test_nonexistent_node_id_returns_404(self, django_user_model):
        """A node_id that does not exist in the DB must return 404."""
        employee = _make_employee(django_user_model, "df_no_node_404")
        url = reverse(_URL_NAME)
        with patch(
            "ai_assistant.views_b2b.get_llm_provider",
            return_value=_llm_mock(),
        ):
            response = _authed_client(employee).post(
                url, data={"node_id": 999999, "period": "month"}, format="json"
            )
        assert response.status_code == status.HTTP_404_NOT_FOUND, response.data
