"""
Тесты AI-эндпоинтов B2B-портала и панели франчайзи.

POST /api/v1/ai/generate-product-description/
POST /api/v1/ai/demand-forecast/
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from ai_assistant.models import AIInteraction
from network.models import NetworkNode, Order, OrderItem, Product, UserProfile
from network.tests.factories import (
    FactoryNodeFactory,
    ProductFactory,
    RetailNetworkFactory,
    UserFactory,
)

API_V1 = "/api/v1"


class _FakeLLMResponse:
    content = "Отличный смартфон с мощным процессором и ёмкой батареей."
    tokens_input = 50
    tokens_output = 30
    cost_usd = 0.001


class _FakeForecastResponse:
    content = "В следующем месяце ожидается рост спроса на смартфоны на 15%."
    tokens_input = 120
    tokens_output = 80
    cost_usd = 0.0025


class TestGenerateProductDescriptionView(APITestCase):
    """Тесты для POST /api/v1/ai/generate-product-description/."""

    def setUp(self) -> None:
        self.user = UserFactory(is_active=True)
        self.url = f"{API_V1}/ai/generate-product-description/"

    def _valid_payload(self) -> dict:
        return {
            "name": "Смартфон TestPhone",
            "brand": "TestBrand",
            "model": "TP-2024",
            "category": "Смартфоны",
            "characteristics": "6.5\" OLED, 8GB RAM, 128GB",
            "language": "ru",
        }

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.post(self.url, self._valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_authenticated_returns_200(self, mock_provider_factory: MagicMock) -> None:
        mock_provider = MagicMock()
        mock_provider.chat.return_value = _FakeLLMResponse()
        mock_provider_factory.return_value = mock_provider

        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        response = self.client.post(self.url, self._valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_response_contains_description(self, mock_provider_factory: MagicMock) -> None:
        mock_provider = MagicMock()
        mock_provider.chat.return_value = _FakeLLMResponse()
        mock_provider_factory.return_value = mock_provider

        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        response = self.client.post(self.url, self._valid_payload(), format="json")
        self.assertIn("description", response.data)
        self.assertIn("provider", response.data)
        self.assertIn("latency_ms", response.data)
        self.assertEqual(response.data["description"], _FakeLLMResponse.content)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_minimal_payload_only_name(self, mock_provider_factory: MagicMock) -> None:
        """Достаточно только названия товара."""
        mock_provider = MagicMock()
        mock_provider.chat.return_value = _FakeLLMResponse()
        mock_provider_factory.return_value = mock_provider

        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        response = self.client.post(self.url, {"name": "Ноутбук X"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_missing_name_returns_400(self) -> None:
        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        response = self.client.post(self.url, {"brand": "Brand"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_llm_failure_returns_503(self, mock_provider_factory: MagicMock) -> None:
        mock_provider = MagicMock()
        mock_provider.chat.side_effect = Exception("LLM unavailable")
        mock_provider_factory.return_value = mock_provider

        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        response = self.client.post(self.url, self._valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_english_language_option(self, mock_provider_factory: MagicMock) -> None:
        mock_provider = MagicMock()
        mock_provider.chat.return_value = _FakeLLMResponse()
        mock_provider_factory.return_value = mock_provider

        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        payload = self._valid_payload()
        payload["language"] = "en"
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        call_args = mock_provider.chat.call_args[0][0]
        system_msg = next(m["content"] for m in call_args if m["role"] == "system")
        self.assertIn("English", system_msg)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_ai_interaction_record_created_in_db(self, mock_provider_factory: MagicMock) -> None:
        """Успешный вызов generate-product-description создаёт запись AIInteraction в БД."""
        mock_provider = MagicMock()
        mock_provider.chat.return_value = _FakeLLMResponse()
        mock_provider_factory.return_value = mock_provider

        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        before = AIInteraction.objects.count()
        self.client.post(self.url, self._valid_payload(), format="json")

        self.assertEqual(AIInteraction.objects.count(), before + 1)
        interaction = AIInteraction.objects.filter(
            user=self.user,
            session_id="generate-product-description",
        ).first()
        self.assertIsNotNone(interaction)
        assert interaction is not None  # mypy
        self.assertEqual(interaction.output, _FakeLLMResponse.content)
        self.assertEqual(interaction.tokens_input, _FakeLLMResponse.tokens_input)
        self.assertEqual(interaction.tokens_output, _FakeLLMResponse.tokens_output)
        self.assertEqual(float(interaction.cost_usd), _FakeLLMResponse.cost_usd)
        self.assertEqual(len(interaction.input_messages), 2)
        self.assertEqual(interaction.input_messages[0]["role"], "system")
        self.assertEqual(interaction.input_messages[1]["role"], "user")

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_llm_failure_does_not_persist_interaction(self, mock_provider_factory: MagicMock) -> None:
        """При сбое LLM запись AIInteraction не создаётся."""
        mock_provider = MagicMock()
        mock_provider.chat.side_effect = Exception("LLM unavailable")
        mock_provider_factory.return_value = mock_provider

        self.client.force_authenticate(user=self.user)  # type: ignore[arg-type]
        before = AIInteraction.objects.count()
        self.client.post(self.url, self._valid_payload(), format="json")
        self.assertEqual(AIInteraction.objects.count(), before)


class TestDemandForecastView(APITestCase):
    """Тесты для POST /api/v1/ai/demand-forecast/.

    Покрывают:
    - permissions (401 / 403 / 200);
    - валидацию входных данных (period, node_id);
    - сценарий «узел не найден» (404);
    - happy-path с историей заказов и без неё;
    - все три варианта периода (week / month / quarter);
    - фильтрацию заказов только по статусам CONFIRMED/SHIPPED/DELIVERED;
    - агрегацию топ-5 товаров по количеству продаж;
    - формирование промпта (узел, выручка, топ-товары);
    - обработку сбоя LLM (503);
    - сохранение AIInteraction в БД.
    """

    def setUp(self) -> None:
        self.url = f"{API_V1}/ai/demand-forecast/"
        # Сотрудник (UserFactory.is_staff=True → IsActiveEmployee пропускает).
        self.employee = UserFactory()
        # Узел сети — розничная точка с поставщиком-заводом.
        self.node = RetailNetworkFactory(name="Точка №1", city="Казань")

    # -- Хелперы ----------------------------------------------------------

    def _make_provider(self, response_obj: object | None = None) -> MagicMock:
        provider = MagicMock()
        provider.chat.return_value = response_obj or _FakeForecastResponse()
        return provider

    def _make_order(
        self,
        *,
        status_value: str = Order.Status.CONFIRMED,
        total: str = "1000.00",
        seller: NetworkNode | None = None,
    ) -> Order:
        return Order.objects.create(
            buyer=self.employee,
            seller_node=seller or self.node,
            status=status_value,
            total_amount=Decimal(total),
        )

    def _make_product(self, name: str) -> Product:
        return ProductFactory(name=name, network_node=self.node)

    # -- Permissions ------------------------------------------------------

    def test_unauthenticated_returns_401(self) -> None:
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_returns_403(self) -> None:
        """CUSTOMER без is_staff → IsActiveEmployee отказывает."""
        customer = User.objects.create_user(
            username="customer1",
            email="customer1@example.com",
            password="pass12345",
            is_staff=False,
        )
        # signals автосоздают UserProfile с CUSTOMER — оставляем как есть.
        UserProfile.objects.filter(user=customer).update(
            account_type=UserProfile.AccountType.CUSTOMER
        )
        self.client.force_authenticate(user=customer)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # -- Валидация --------------------------------------------------------

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_invalid_period_returns_400(
        self, mock_provider_factory: MagicMock
    ) -> None:
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "year"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        # LLM не должен вызываться при ошибке валидации.
        mock_provider_factory.assert_not_called()

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_missing_node_id_returns_400(
        self, mock_provider_factory: MagicMock
    ) -> None:
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(self.url, {"period": "month"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        mock_provider_factory.assert_not_called()

    def test_default_period_is_month(self) -> None:
        """Если period не передан — используется month."""
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        with patch(
            "ai_assistant.views_b2b.get_llm_provider",
            return_value=self._make_provider(),
        ):
            response = self.client.post(
                self.url, {"node_id": self.node.pk}, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["period"], "month")

    # -- 404 на несуществующий узел --------------------------------------

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_node_not_found_returns_404(
        self, mock_provider_factory: MagicMock
    ) -> None:
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": 999999, "period": "month"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("detail", response.data)
        # LLM не должен вызываться, если узел не найден.
        mock_provider_factory.assert_not_called()

    # -- Happy path -------------------------------------------------------

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_authenticated_employee_returns_200(
        self, mock_provider_factory: MagicMock
    ) -> None:
        mock_provider_factory.return_value = self._make_provider()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_response_structure(self, mock_provider_factory: MagicMock) -> None:
        mock_provider_factory.return_value = self._make_provider()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        for key in ("node_id", "node_name", "period", "forecast", "provider", "latency_ms"):
            self.assertIn(key, response.data)
        self.assertEqual(response.data["node_id"], self.node.pk)
        self.assertEqual(response.data["node_name"], self.node.name)
        self.assertEqual(response.data["period"], "month")
        self.assertEqual(response.data["forecast"], _FakeForecastResponse.content)
        self.assertIsInstance(response.data["latency_ms"], int)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_no_orders_works(self, mock_provider_factory: MagicMock) -> None:
        """Узел без истории заказов — прогноз всё равно формируется."""
        mock_provider_factory.return_value = self._make_provider()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Проверяем что в промпт попало "нет данных" и нулевая выручка.
        call_args = mock_provider_factory.return_value.chat.call_args[0][0]
        user_msg = next(m["content"] for m in call_args if m["role"] == "user")
        self.assertIn("нет данных", user_msg)
        self.assertIn("0.00", user_msg)
        self.assertIn("Всего заказов в истории: 0", user_msg)

    # -- Период -----------------------------------------------------------

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_period_week(self, mock_provider_factory: MagicMock) -> None:
        mock_provider_factory.return_value = self._make_provider()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "week"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["period"], "week")
        call_args = mock_provider_factory.return_value.chat.call_args[0][0]
        user_msg = next(m["content"] for m in call_args if m["role"] == "user")
        self.assertIn("неделю", user_msg)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_period_quarter(self, mock_provider_factory: MagicMock) -> None:
        mock_provider_factory.return_value = self._make_provider()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "quarter"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["period"], "quarter")
        call_args = mock_provider_factory.return_value.chat.call_args[0][0]
        user_msg = next(m["content"] for m in call_args if m["role"] == "user")
        self.assertIn("квартал", user_msg)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_period_month_label(self, mock_provider_factory: MagicMock) -> None:
        mock_provider_factory.return_value = self._make_provider()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        call_args = mock_provider_factory.return_value.chat.call_args[0][0]
        user_msg = next(m["content"] for m in call_args if m["role"] == "user")
        self.assertIn("месяц", user_msg)

    # -- Агрегация --------------------------------------------------------

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_only_relevant_statuses_counted(
        self, mock_provider_factory: MagicMock
    ) -> None:
        """PENDING и CANCELLED заказы исключаются из агрегации."""
        # Эти три должны попасть в выборку:
        self._make_order(status_value=Order.Status.CONFIRMED, total="100.00")
        self._make_order(status_value=Order.Status.SHIPPED, total="200.00")
        self._make_order(status_value=Order.Status.DELIVERED, total="300.00")
        # Эти два — нет:
        self._make_order(status_value=Order.Status.PENDING, total="9999.00")
        self._make_order(status_value=Order.Status.CANCELLED, total="9999.00")
        # И заказ на чужой узел тоже не должен попасть.
        other_node = FactoryNodeFactory(name="Чужой узел")
        self._make_order(
            status_value=Order.Status.CONFIRMED,
            total="9999.00",
            seller=other_node,
        )

        mock_provider_factory.return_value = self._make_provider()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        call_args = mock_provider_factory.return_value.chat.call_args[0][0]
        user_msg = next(m["content"] for m in call_args if m["role"] == "user")
        self.assertIn("Всего заказов в истории: 3", user_msg)
        # Сумма 100 + 200 + 300 = 600 руб.
        self.assertIn("600.00", user_msg)
        self.assertNotIn("9999", user_msg)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_top_5_products_in_prompt(
        self, mock_provider_factory: MagicMock
    ) -> None:
        """Топ-5 товаров по количеству продаж попадают в промпт."""
        # Создадим 6 продуктов с убывающим количеством продаж.
        products_qty = [
            ("Смартфон A", 50),
            ("Ноутбук B", 40),
            ("Планшет C", 30),
            ("Часы D", 20),
            ("Наушники E", 10),
            ("Зарядка F", 5),  # этот не должен попасть в топ-5
        ]
        order = self._make_order(status_value=Order.Status.DELIVERED, total="10000.00")
        for name, qty in products_qty:
            product = self._make_product(name)
            OrderItem.objects.create(
                order=order,
                product=product,
                quantity=qty,
                unit_price=Decimal("100.00"),
            )

        mock_provider_factory.return_value = self._make_provider()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        call_args = mock_provider_factory.return_value.chat.call_args[0][0]
        user_msg = next(m["content"] for m in call_args if m["role"] == "user")

        # Топ-5 присутствуют, шестой — нет.
        for name, qty in products_qty[:5]:
            self.assertIn(name, user_msg)
            self.assertIn(f"{qty} шт.", user_msg)
        self.assertNotIn("Зарядка F", user_msg)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_node_metadata_in_prompt(
        self, mock_provider_factory: MagicMock
    ) -> None:
        """Имя, тип и город узла попадают в user-сообщение промпта."""
        mock_provider_factory.return_value = self._make_provider()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        call_args = mock_provider_factory.return_value.chat.call_args[0][0]
        user_msg = next(m["content"] for m in call_args if m["role"] == "user")
        self.assertIn(self.node.name, user_msg)
        self.assertIn(self.node.city, user_msg)
        self.assertIn(self.node.get_node_type_display(), user_msg)  # type: ignore[attr-defined]

    # -- Сбой LLM ---------------------------------------------------------

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_llm_failure_returns_503(self, mock_provider_factory: MagicMock) -> None:
        provider = MagicMock()
        provider.chat.side_effect = Exception("LLM down")
        mock_provider_factory.return_value = provider

        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        response = self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn("detail", response.data)

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_llm_failure_does_not_persist_interaction(
        self, mock_provider_factory: MagicMock
    ) -> None:
        provider = MagicMock()
        provider.chat.side_effect = Exception("LLM down")
        mock_provider_factory.return_value = provider

        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        before = AIInteraction.objects.count()
        self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        self.assertEqual(AIInteraction.objects.count(), before)

    # -- Сохранение AIInteraction ----------------------------------------

    @patch("ai_assistant.views_b2b.get_llm_provider")
    def test_ai_interaction_saved(self, mock_provider_factory: MagicMock) -> None:
        mock_provider_factory.return_value = self._make_provider()
        self.client.force_authenticate(user=self.employee)  # type: ignore[arg-type]
        self.client.post(
            self.url, {"node_id": self.node.pk, "period": "month"}, format="json"
        )
        interaction = AIInteraction.objects.filter(
            user=self.employee, session_id="demand-forecast"
        ).first()
        self.assertIsNotNone(interaction)
        assert interaction is not None  # mypy
        self.assertEqual(interaction.output, _FakeForecastResponse.content)
        self.assertEqual(interaction.tokens_input, _FakeForecastResponse.tokens_input)
        self.assertEqual(interaction.tokens_output, _FakeForecastResponse.tokens_output)
        self.assertEqual(
            float(interaction.cost_usd),
            _FakeForecastResponse.cost_usd,
        )
        self.assertEqual(len(interaction.input_messages), 2)
        self.assertEqual(interaction.input_messages[0]["role"], "system")
        self.assertEqual(interaction.input_messages[1]["role"], "user")
