"""
Сервис прогноза спроса для франчайзинговой сети.

Строит числовой ряд (history_points + forecast_points) и текстовый нарратив на
основе исторических StockMovement (OUT) через LLM.
Фолбэк: 7-дневная скользящая средняя при недоступности LLM.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal

from django.db.models import Sum
from django.db.models.functions import TruncDate

logger = logging.getLogger(__name__)

Period = Literal["week", "month", "quarter"]

PERIOD_FORECAST_DAYS: dict[str, int] = {
    "week": 7,
    "month": 30,
    "quarter": 90,
}
PERIOD_HISTORY_DAYS: dict[str, int] = {
    "week": 60,
    "month": 60,
    "quarter": 90,
}
PERIOD_LABELS: dict[str, str] = {
    "week": "неделю",
    "month": "месяц",
    "quarter": "квартал",
}


@dataclass
class DataPoint:
    date: str
    value: float


@dataclass
class ForecastResult:
    node_id: int
    node_name: str
    period: str
    history_points: list[DataPoint] = field(default_factory=list)
    forecast_points: list[DataPoint] = field(default_factory=list)
    forecast_text: str = ""
    fallback: bool = False
    provider: str = ""
    latency_ms: int = 0


def _get_history_points(node_id: int, history_days: int) -> list[DataPoint]:
    """Получить исторические данные продаж узла по StockMovement (OUT)."""
    from network.models import StockMovement

    since = datetime.now().date() - timedelta(days=history_days)
    qs = (
        StockMovement.objects.filter(
            inventory__node_id=node_id,
            movement_type=StockMovement.MovementType.OUT,
            created_at__date__gte=since,
        )
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(total=Sum("quantity"))
        .order_by("day")
    )
    return [
        DataPoint(date=row["day"].isoformat(), value=abs(int(row["total"])))
        for row in qs
        if row["total"] is not None
    ]


def _moving_average_forecast(
    history: list[DataPoint], forecast_days: int, start_date: date
) -> list[DataPoint]:
    """7-дневная скользящая средняя как резервный алгоритм прогноза."""
    if not history:
        avg = 0.0
    else:
        window = history[-7:] if len(history) >= 7 else history
        avg = sum(p.value for p in window) / len(window)

    result = []
    for i in range(forecast_days):
        d = start_date + timedelta(days=i + 1)
        result.append(DataPoint(date=d.isoformat(), value=round(avg, 1)))
    return result


def _parse_llm_json(content: str) -> dict:
    """Извлекает JSON из ответа LLM, пропуская markdown-обёртки."""
    cleaned = re.sub(r"```(?:json)?", "", content).replace("```", "").strip()
    start = cleaned.find("{")
    if start == -1:
        raise ValueError("No JSON object found in LLM response")
    depth = 0
    for i, ch in enumerate(cleaned[start:], start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(cleaned[start : i + 1])
    raise ValueError("Incomplete JSON in LLM response")


def _llm_forecast(
    node_name: str,
    node_city: str,
    history: list[DataPoint],
    period: Period,
    forecast_days: int,
    start_date: date,
) -> tuple[list[DataPoint], str, int]:
    """Вызов LLM для прогноза. Возвращает (forecast_points, forecast_text, latency_ms)."""
    from ai_assistant.providers.factory import get_llm_provider

    history_text = "\n".join(f"{p.date}: {p.value} ед." for p in history) or "нет данных"
    period_label = PERIOD_LABELS.get(period, period)
    next_day = (start_date + timedelta(days=1)).isoformat()

    system_prompt = (
        "Ты — аналитик спроса. Проанализируй временной ряд продаж и верни ТОЛЬКО "
        "JSON-объект без пояснений вне JSON. Формат ответа строго:\n"
        '{"forecast_text": "<3-5 предложений на русском>", '
        '"forecast_points": [{"date": "YYYY-MM-DD", "value": <число>}, ...]}'
    )
    user_msg = (
        f"Узел: {node_name} ({node_city}).\n"
        f"Период прогноза: {period_label} ({forecast_days} дней).\n"
        f"Исторические продажи (дата: кол-во ед.):\n{history_text}\n\n"
        f"Сформируй forecast_points начиная с {next_day} на {forecast_days} дней."
    )

    provider = get_llm_provider()
    t0 = time.monotonic()
    response = provider.chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_msg},
    ])
    latency_ms = int((time.monotonic() - t0) * 1000)

    parsed = _parse_llm_json(response.content)
    raw_points = parsed.get("forecast_points", [])
    forecast_text = str(parsed.get("forecast_text", ""))

    forecast_points: list[DataPoint] = []
    for pt in raw_points:
        try:
            forecast_points.append(DataPoint(date=str(pt["date"]), value=float(pt["value"])))
        except (KeyError, TypeError, ValueError):
            continue

    if not forecast_points:
        raise ValueError("LLM returned empty forecast_points")

    return forecast_points, forecast_text, latency_ms


def get_forecast(node_id: int, period: Period) -> ForecastResult:
    """
    Основная точка входа.

    Строит прогноз для узла на указанный период.
    При ошибке LLM — использует скользящую среднюю (fallback=True).
    """
    from electronics_network.config import app_settings
    from network.models import NetworkNode

    node = NetworkNode.objects.get(pk=node_id)

    history_days = PERIOD_HISTORY_DAYS[period]
    forecast_days = PERIOD_FORECAST_DAYS[period]
    history = _get_history_points(node_id, history_days)
    start_date = datetime.now().date()

    try:
        forecast_points, forecast_text, latency_ms = _llm_forecast(
            node.name, node.city, history, period, forecast_days, start_date
        )
        fallback = False
        provider_name = app_settings.ai_provider
    except Exception:
        logger.exception(
            "LLM forecast failed for node=%s period=%s, using fallback",
            node_id,
            period,
        )
        forecast_points = _moving_average_forecast(history, forecast_days, start_date)
        forecast_text = (
            "Прогноз построен на основе скользящей средней за последние 7 дней. "
            "AI-сервис временно недоступен."
        )
        latency_ms = 0
        fallback = True
        provider_name = "moving_average"

    return ForecastResult(
        node_id=node.pk,
        node_name=node.name,
        period=period,
        history_points=history,
        forecast_points=forecast_points,
        forecast_text=forecast_text,
        fallback=fallback,
        provider=provider_name,
        latency_ms=latency_ms,
    )
