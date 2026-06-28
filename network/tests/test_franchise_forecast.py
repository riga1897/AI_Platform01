"""
Тесты сервиса прогноза спроса и эндпоинта GET /api/v1/franchise/forecast/.

Покрывают:
- _parse_llm_json: plain JSON, markdown-обёртка, вложенный JSON, нет JSON
- _moving_average_forecast: пустая история, кол-во точек, даты, окно 7 дней
- _get_history_points: только OUT, исключение вне окна, пустой результат
- get_forecast: фолбэк при ошибке LLM, периоды week/month/quarter, node not found, LLM success
- ForecastView: auth, 400 (нет node_id, неверный period, нечисловой node_id),
  404 (узел не найден), 200 (shape), дефолтный period=month, fallback=true
"""
from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import Inventory, NetworkNode, Product, StockMovement
from network.services.forecaster import (
    DataPoint,
    ForecastResult,
    _get_history_points,
    _moving_average_forecast,
    _parse_llm_json,
    get_forecast,
)

API_V1 = "/api/v1"


# ─── Helpers ──────────────────────────────────────────────────────────────────


def make_employee(username: str = "emp_fc"):
    from django.contrib.auth import get_user_model

    User = get_user_model()
    return User.objects.create_user(
        username=username,
        email=f"{username}@test.com",
        password="pass",
        is_staff=True,
    )


def make_factory(name: str = "Factory") -> NetworkNode:
    return NetworkNode.objects.create(
        name=name,
        node_type=NetworkNode.NodeType.FACTORY,
        email=f"{name.lower()}@test.com",
        country="RU",
        city="Москва",
        street="ул. Завод",
        house_number="1",
    )


def make_retail(name: str = "Retail", factory: NetworkNode | None = None) -> NetworkNode:
    if factory is None:
        factory = (
            NetworkNode.objects.filter(node_type=NetworkNode.NodeType.FACTORY).first()
            or make_factory()
        )
    return NetworkNode.objects.create(
        name=name,
        node_type=NetworkNode.NodeType.RETAIL_NETWORK,
        supplier=factory,
        email=f"{name.lower()}@test.com",
        country="RU",
        city="Москва",
        street="ул. Тест",
        house_number="1",
    )


def make_product(node: NetworkNode, name: str = "Товар") -> "Product":
    from network.models import Product

    return Product.objects.create(
        name=name,
        model="MOD-1",
        release_date=date(2024, 1, 1),
        network_node=node,
        price=100,
    )


def make_inventory(node: NetworkNode, product: "Product") -> Inventory:
    inv, _ = Inventory.objects.get_or_create(
        node=node, product=product, defaults={"quantity": 100, "min_stock_level": 5}
    )
    return inv


def make_out_movement(inventory: Inventory, qty: int = 5, days_ago: int = 10) -> StockMovement:
    from django.utils import timezone

    ts = timezone.now() - timedelta(days=days_ago)
    sm = StockMovement.objects.create(
        inventory=inventory,
        movement_type=StockMovement.MovementType.OUT,
        quantity=-qty,
        note="test sale",
    )
    StockMovement.objects.filter(pk=sm.pk).update(created_at=ts)
    return sm


# ─── Unit: _parse_llm_json ────────────────────────────────────────────────────


class TestParseLlmJson(TestCase):
    def test_plain_json(self) -> None:
        data = _parse_llm_json('{"forecast_text": "ok", "forecast_points": []}')
        self.assertEqual(data["forecast_text"], "ok")

    def test_markdown_wrapped(self) -> None:
        data = _parse_llm_json(
            '```json\n{"forecast_text": "ok", "forecast_points": []}\n```'
        )
        self.assertEqual(data["forecast_text"], "ok")

    def test_nested_json(self) -> None:
        content = (
            '{"forecast_text": "hello", '
            '"forecast_points": [{"date": "2026-06-01", "value": 10}]}'
        )
        data = _parse_llm_json(content)
        self.assertEqual(len(data["forecast_points"]), 1)

    def test_no_json_raises(self) -> None:
        with self.assertRaises(ValueError):
            _parse_llm_json("no json here")

    def test_incomplete_json_raises(self) -> None:
        with self.assertRaises(ValueError):
            _parse_llm_json('{"forecast_text": "incomplete"')


# ─── Unit: _moving_average_forecast ──────────────────────────────────────────


class TestMovingAverageForecast(TestCase):
    def test_empty_history_returns_zeros(self) -> None:
        result = _moving_average_forecast([], 7, date(2026, 6, 1))
        self.assertEqual(len(result), 7)
        for pt in result:
            self.assertEqual(pt.value, 0.0)

    def test_returns_correct_count_week(self) -> None:
        history = [DataPoint(date="2026-05-01", value=10.0)] * 10
        result = _moving_average_forecast(history, 7, date(2026, 6, 1))
        self.assertEqual(len(result), 7)

    def test_returns_correct_count_month(self) -> None:
        history = [DataPoint(date="2026-05-01", value=5.0)]
        result = _moving_average_forecast(history, 30, date(2026, 6, 1))
        self.assertEqual(len(result), 30)

    def test_returns_correct_count_quarter(self) -> None:
        result = _moving_average_forecast([], 90, date(2026, 6, 1))
        self.assertEqual(len(result), 90)

    def test_dates_start_day_after_start(self) -> None:
        start = date(2026, 6, 1)
        result = _moving_average_forecast(
            [DataPoint(date="2026-05-01", value=5.0)], 3, start
        )
        self.assertEqual(result[0].date, "2026-06-02")
        self.assertEqual(result[2].date, "2026-06-04")

    def test_uses_last_7_points_window(self) -> None:
        history = [DataPoint(date=f"2026-05-{i:02d}", value=float(i)) for i in range(1, 15)]
        result = _moving_average_forecast(history, 1, date(2026, 6, 1))
        last_7 = [float(i) for i in range(8, 15)]
        expected_avg = round(sum(last_7) / 7, 1)
        self.assertEqual(result[0].value, expected_avg)

    def test_single_point_history(self) -> None:
        result = _moving_average_forecast(
            [DataPoint(date="2026-05-01", value=20.0)], 5, date(2026, 6, 1)
        )
        self.assertEqual(len(result), 5)
        for pt in result:
            self.assertGreater(pt.value, 0)


# ─── Unit: _get_history_points ────────────────────────────────────────────────


class TestGetHistoryPoints(TestCase):
    def setUp(self) -> None:
        self.factory = make_factory("HistFactory")
        self.node = make_retail("HistNode", self.factory)
        self.product = make_product(self.node, "HistProd")
        self.inventory = make_inventory(self.node, self.product)

    def test_returns_out_movements_only(self) -> None:
        make_out_movement(self.inventory, qty=5, days_ago=5)
        StockMovement.objects.create(
            inventory=self.inventory,
            movement_type=StockMovement.MovementType.IN,
            quantity=10,
        )
        points = _get_history_points(self.node.pk, 30)
        self.assertGreaterEqual(len(points), 1)
        for pt in points:
            self.assertGreater(pt.value, 0)

    def test_excludes_movements_outside_window(self) -> None:
        make_out_movement(self.inventory, qty=3, days_ago=90)
        points = _get_history_points(self.node.pk, 30)
        self.assertEqual(len(points), 0)

    def test_empty_when_no_movements(self) -> None:
        points = _get_history_points(self.node.pk, 30)
        self.assertEqual(points, [])

    def test_multiple_movements_same_day_aggregated(self) -> None:
        make_out_movement(self.inventory, qty=4, days_ago=3)
        make_out_movement(self.inventory, qty=6, days_ago=3)
        points = _get_history_points(self.node.pk, 30)
        self.assertEqual(len(points), 1)
        self.assertEqual(points[0].value, 10)

    def test_movements_sorted_by_date(self) -> None:
        make_out_movement(self.inventory, qty=2, days_ago=10)
        make_out_movement(self.inventory, qty=3, days_ago=5)
        points = _get_history_points(self.node.pk, 30)
        dates = [p.date for p in points]
        self.assertEqual(dates, sorted(dates))


# ─── Unit: get_forecast ───────────────────────────────────────────────────────


class TestGetForecast(TestCase):
    def setUp(self) -> None:
        self.factory = make_factory("FcFactory")
        self.node = make_retail("FcNode", self.factory)
        self.product = make_product(self.node)
        self.inventory = make_inventory(self.node, self.product)
        for d in range(5, 25, 3):
            make_out_movement(self.inventory, qty=3, days_ago=d)

    def test_fallback_when_llm_unavailable(self) -> None:
        with patch(
            "network.services.forecaster._llm_forecast",
            side_effect=Exception("LLM down"),
        ):
            result = get_forecast(self.node.pk, "week")
        self.assertTrue(result.fallback)
        self.assertEqual(result.provider, "moving_average")
        self.assertEqual(len(result.forecast_points), 7)
        self.assertGreater(len(result.history_points), 0)

    def test_fallback_month_returns_30_points(self) -> None:
        with patch(
            "network.services.forecaster._llm_forecast",
            side_effect=Exception("down"),
        ):
            result = get_forecast(self.node.pk, "month")
        self.assertEqual(len(result.forecast_points), 30)

    def test_fallback_quarter_returns_90_points(self) -> None:
        with patch(
            "network.services.forecaster._llm_forecast",
            side_effect=Exception("down"),
        ):
            result = get_forecast(self.node.pk, "quarter")
        self.assertEqual(len(result.forecast_points), 90)

    def test_node_not_found_raises(self) -> None:
        with self.assertRaises(NetworkNode.DoesNotExist):
            get_forecast(99999, "week")

    def test_llm_success_path(self) -> None:
        mock_points = [DataPoint(date="2026-06-01", value=10.0)]
        with patch(
            "network.services.forecaster._llm_forecast",
            return_value=(mock_points, "Прогноз хороший", 123),
        ):
            result = get_forecast(self.node.pk, "week")
        self.assertFalse(result.fallback)
        self.assertEqual(result.forecast_text, "Прогноз хороший")
        self.assertEqual(result.latency_ms, 123)
        self.assertEqual(len(result.forecast_points), 1)

    def test_result_contains_node_metadata(self) -> None:
        with patch(
            "network.services.forecaster._llm_forecast",
            side_effect=Exception("down"),
        ):
            result = get_forecast(self.node.pk, "week")
        self.assertEqual(result.node_id, self.node.pk)
        self.assertEqual(result.node_name, self.node.name)
        self.assertEqual(result.period, "week")

    def test_fallback_text_set(self) -> None:
        with patch(
            "network.services.forecaster._llm_forecast",
            side_effect=Exception("down"),
        ):
            result = get_forecast(self.node.pk, "week")
        self.assertIn("скользящей средней", result.forecast_text)


# ─── Integration: ForecastView ────────────────────────────────────────────────


class TestForecastView(APITestCase):
    def setUp(self) -> None:
        self.user = make_employee("fc_view_emp")
        self.client.force_authenticate(user=self.user)
        factory = make_factory("ViewFactory")
        self.node = make_retail("ViewNode", factory)
        self.product = make_product(self.node, "ViewProd")
        self.inventory = make_inventory(self.node, self.product)
        for d in range(5, 20, 3):
            make_out_movement(self.inventory, qty=4, days_ago=d)

    def _mock_result(self, period: str = "week", fallback: bool = False) -> ForecastResult:
        return ForecastResult(
            node_id=self.node.pk,
            node_name=self.node.name,
            period=period,
            history_points=[DataPoint(date="2026-05-01", value=5.0)],
            forecast_points=[DataPoint(date="2026-06-01", value=6.0)],
            forecast_text="Прогноз: умеренный рост",
            fallback=fallback,
            provider="openai" if not fallback else "moving_average",
            latency_ms=500,
        )

    def test_requires_auth(self) -> None:
        self.client.logout()
        res = self.client.get(
            f"{API_V1}/franchise/forecast/?node_id={self.node.pk}&period=week"
        )
        self.assertIn(
            res.status_code,
            [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN],
        )

    def test_missing_node_id_returns_400(self) -> None:
        res = self.client.get(f"{API_V1}/franchise/forecast/?period=week")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_period_returns_400(self) -> None:
        res = self.client.get(
            f"{API_V1}/franchise/forecast/?node_id={self.node.pk}&period=year"
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_non_integer_node_id_returns_400(self) -> None:
        res = self.client.get(f"{API_V1}/franchise/forecast/?node_id=abc&period=week")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_nonexistent_node_returns_404(self) -> None:
        with patch(
            "network.views.franchise_forecast.get_forecast",
            side_effect=NetworkNode.DoesNotExist,
        ):
            res = self.client.get(
                f"{API_V1}/franchise/forecast/?node_id=99999&period=week"
            )
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_success_response_shape(self) -> None:
        with patch(
            "network.views.franchise_forecast.get_forecast",
            return_value=self._mock_result(),
        ):
            res = self.client.get(
                f"{API_V1}/franchise/forecast/?node_id={self.node.pk}&period=week"
            )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json()
        for key in (
            "node_id", "node_name", "period",
            "history_points", "forecast_points",
            "forecast_text", "fallback", "provider", "latency_ms",
        ):
            self.assertIn(key, data)
        self.assertFalse(data["fallback"])
        self.assertEqual(data["history_points"][0]["date"], "2026-05-01")
        self.assertEqual(data["forecast_points"][0]["value"], 6.0)

    def test_default_period_is_month(self) -> None:
        with patch(
            "network.views.franchise_forecast.get_forecast",
            return_value=self._mock_result("month"),
        ) as m:
            self.client.get(f"{API_V1}/franchise/forecast/?node_id={self.node.pk}")
            m.assert_called_once_with(self.node.pk, "month")

    def test_fallback_true_propagated(self) -> None:
        with patch(
            "network.views.franchise_forecast.get_forecast",
            return_value=self._mock_result(fallback=True),
        ):
            res = self.client.get(
                f"{API_V1}/franchise/forecast/?node_id={self.node.pk}&period=week"
            )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.json()["fallback"])
        self.assertEqual(res.json()["provider"], "moving_average")

    def test_all_periods_accepted(self) -> None:
        for period in ("week", "month", "quarter"):
            with patch(
                "network.views.franchise_forecast.get_forecast",
                return_value=self._mock_result(period),
            ):
                res = self.client.get(
                    f"{API_V1}/franchise/forecast/?node_id={self.node.pk}&period={period}"
                )
            self.assertEqual(res.status_code, status.HTTP_200_OK, f"period={period} failed")
