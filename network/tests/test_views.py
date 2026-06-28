"""
Тесты представлений (views) API приложения network.

Проверяют CRUD операции, фильтрацию и права доступа.
URL-префикс: /api/v1/ (версионированный API).
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

import pytest
from django.test import override_settings
from rest_framework import status
from rest_framework.response import Response as DRFResponse
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from network.models import Category, NetworkNode
from network.tests.factories import (
    FactoryNodeFactory,
    ProductFactory,
    RetailNetworkFactory,
    UserFactory,
)

API_V1 = "/api/v1"


@pytest.mark.django_db
class TestNetworkNodeViewSet:
    """Тесты ViewSet для NetworkNode."""

    def setup_method(self) -> None:
        """Инициализация клиента и пользователя."""
        self.client = APIClient()
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_list_nodes(self) -> None:
        """Тест получения списка узлов сети."""
        FactoryNodeFactory()
        RetailNetworkFactory()

        response = self.client.get(f"{API_V1}/network-nodes/")
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 3

    def test_retrieve_node(self) -> None:
        """Тест получения одного узла сети."""
        factory_node = FactoryNodeFactory(name="Тестовый завод")

        response = self.client.get(f"{API_V1}/network-nodes/{factory_node.pk}/")  # type: ignore[attr-defined]
        assert response.status_code == status.HTTP_200_OK
        assert response.data["name"] == "Тестовый завод"

    def test_create_factory_node(self) -> None:
        """Тест создания завода через API."""
        data = {
            "name": "Новый завод",
            "node_type": "FACTORY",
            "email": "new@factory.com",
            "country": "Россия",
            "city": "Москва",
            "street": "Ленина",
            "house_number": "1",
        }
        response = self.client.post(f"{API_V1}/network-nodes/", data)
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["hierarchy_level"] == 0

    def test_create_retail_node(self) -> None:
        """Тест создания розничной сети через API."""
        factory_node = FactoryNodeFactory()
        data = {
            "name": "Новая сеть",
            "node_type": "RETAIL_NETWORK",
            "email": "new@retail.com",
            "country": "Россия",
            "city": "Москва",
            "street": "Ленина",
            "house_number": "2",
            "supplier": factory_node.pk,  # type: ignore[attr-defined]
        }
        response = self.client.post(f"{API_V1}/network-nodes/", data)
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["hierarchy_level"] == 1

    def test_update_node(self) -> None:
        """Тест обновления узла сети."""
        factory_node = FactoryNodeFactory()
        data = {
            "name": "Обновлённый завод",
            "node_type": "FACTORY",
            "email": "updated@factory.com",
            "country": "Россия",
            "city": "Москва",
            "street": "Ленина",
            "house_number": "1",
        }
        response = self.client.put(
            f"{API_V1}/network-nodes/{factory_node.pk}/",
            data,  # type: ignore[attr-defined]
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["name"] == "Обновлённый завод"

    def test_partial_update_node(self) -> None:
        """Тест частичного обновления узла сети."""
        factory_node = FactoryNodeFactory()
        response = self.client.patch(
            f"{API_V1}/network-nodes/{factory_node.pk}/",  # type: ignore[attr-defined]
            {"name": "Частично обновлённый"},
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["name"] == "Частично обновлённый"

    def test_delete_node(self) -> None:
        """Тест удаления узла сети."""
        factory_node = FactoryNodeFactory()
        response = self.client.delete(f"{API_V1}/network-nodes/{factory_node.pk}/")  # type: ignore[attr-defined]
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not NetworkNode.objects.filter(pk=factory_node.pk).exists()  # type: ignore[attr-defined]

    def test_debt_cannot_be_updated_via_api(self) -> None:
        """Тест: задолженность нельзя обновить через API."""
        factory_node = FactoryNodeFactory()
        response = self.client.patch(
            f"{API_V1}/network-nodes/{factory_node.pk}/",  # type: ignore[attr-defined]
            {"debt": "99999.99"},
        )
        assert response.status_code == status.HTTP_200_OK
        factory_node.refresh_from_db()  # type: ignore[attr-defined]
        assert factory_node.debt == Decimal("0.00")

    def test_filter_by_country(self) -> None:
        """Тест фильтрации по стране."""
        FactoryNodeFactory(country="Россия")
        FactoryNodeFactory(country="Казахстан")

        response = self.client.get(f"{API_V1}/network-nodes/?country=Россия")
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]["country"] == "Россия"

    def test_filter_by_country_case_insensitive(self) -> None:
        """Тест регистронезависимой фильтрации по стране."""
        FactoryNodeFactory(country="Россия")

        response = self.client.get(f"{API_V1}/network-nodes/?country=россия")
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1

    def test_unauthenticated_access_denied(self) -> None:
        """Тест: неаутентифицированный пользователь не имеет доступа."""
        self.client.logout()
        response = self.client.get(f"{API_V1}/network-nodes/")
        assert response.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        )

    def test_inactive_user_access_denied(self) -> None:
        """Тест: неактивный пользователь не имеет доступа."""
        inactive_user = UserFactory(is_active=False)
        self.client.force_authenticate(user=inactive_user)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/network-nodes/")
        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
class TestProductViewSet:
    """Тесты ViewSet для Product."""

    def setup_method(self) -> None:
        """Инициализация клиента и пользователя."""
        self.client = APIClient()
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_list_products(self) -> None:
        """Тест получения списка продуктов."""
        ProductFactory()
        response = self.client.get(f"{API_V1}/products/")
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1

    def test_create_product(self) -> None:
        """Тест создания продукта через API."""
        factory_node = FactoryNodeFactory()
        category = Category.objects.create(name="Тестовая категория")
        data = {
            "name": "Новый продукт",
            "model": "NP-1",
            "release_date": "2024-06-01",
            "network_node": factory_node.pk,  # type: ignore[attr-defined]
            "category": category.pk,
        }
        response = self.client.post(f"{API_V1}/products/", data)
        assert response.status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
class TestApiRoot:
    """Тесты корневого эндпоинта API (/api/v1/)."""

    def setup_method(self) -> None:
        """Инициализация клиента и пользователя."""
        self.client = APIClient()
        self.user = UserFactory(is_active=True)
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]

    def test_api_root_returns_links_for_authenticated(self) -> None:
        """Тест: API Root возвращает ресурсы и auth-ссылки для авторизованного пользователя."""
        response = self.client.get(f"{API_V1}/")
        assert response.status_code == status.HTTP_200_OK
        assert "products" in response.data
        assert "payguard" in response.data["products"]
        assert "legacy_resources" in response.data
        assert "network_nodes" in response.data["legacy_resources"]
        assert "products" in response.data["legacy_resources"]
        assert "auth" in response.data
        auth = response.data["auth"]
        assert "login" in auth
        assert "token_refresh" in auth

    def test_api_root_hides_resources_for_unauthenticated(self) -> None:
        """Тест: API Root скрывает legacy-ресурсы для неавторизованных пользователей."""
        self.client.logout()
        response = self.client.get(f"{API_V1}/")
        assert response.status_code == status.HTTP_200_OK
        assert "auth" in response.data
        assert "products" in response.data
        assert "legacy_resources" not in response.data
        assert "подсказка" in response.data

    def test_root_serves_spa_index(self, tmp_path) -> None:
        """Тест: корневой URL обслуживает SPA index (без редиректа)."""
        spa_index = tmp_path / "index.html"
        spa_index.write_text('<html><body><div id="root"></div></body></html>', encoding="utf-8")
        with override_settings(FRONTEND_SPA_INDEX_HTML=spa_index):
            response = self.client.get("/")
        assert response.status_code == status.HTTP_200_OK
        html = response.content.decode("utf-8")
        assert "<div id=\"root\"></div>" in html


@pytest.mark.django_db
class TestLogoutView:
    """Тесты LogoutView (POST /auth/logout/)."""

    def test_logout_with_another_users_token_returns_400(self) -> None:
        """Refresh-токен, принадлежащий другому пользователю → 400."""
        from network.tests.factories import UserFactory

        user_a = UserFactory(is_active=True)
        user_b = UserFactory(is_active=True)

        token_b = str(RefreshToken.for_user(user_b))  # type: ignore[type-var]

        client = APIClient()
        client.force_authenticate(user=user_a)
        response = client.post("/auth/logout/", {"refresh": token_b}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "не принадлежит" in response.data.get("detail", "")


@pytest.mark.django_db
class TestPasswordResetConfirmRevokeView:
    """Тесты PasswordResetConfirmRevokeTokensView (POST /auth/password/reset/confirm/)."""

    def test_invalid_uid_exception_is_silently_caught(self) -> None:
        """Невалидный uid при успешном ответе родителя — except Exception: pass (строки 147-148)."""
        with patch(
            "dj_rest_auth.views.PasswordResetConfirmView.post",
            return_value=DRFResponse({"detail": "Password has been reset."}, status=200),
        ):
            client = APIClient()
            response = client.post(
                "/auth/password/reset/confirm/",
                {"uid": "ZZZZZZ", "token": "fake-token", "new_password1": "x", "new_password2": "x"},
                format="json",
            )

        assert response.status_code == status.HTTP_200_OK
