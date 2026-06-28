"""
GET /api/v1/franchise/forecast/ — прогноз спроса для узла сети.
"""

from __future__ import annotations

from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from network.permissions import IsActiveEmployee
from network.services.forecaster import PERIOD_FORECAST_DAYS, get_forecast


class ForecastView(APIView):
    """
    Прогноз спроса для франчайзингового узла.

    GET /api/v1/franchise/forecast/?node_id=<id>&period=week|month|quarter

    Использует исторические StockMovement (OUT) и LLM.
    При недоступности LLM — скользящая средняя (fallback=true).
    """

    permission_classes = [IsActiveEmployee]

    @extend_schema(
        summary="Прогноз спроса по франчайзи (LLM + резервный)",
        description=(
            "Возвращает history_points (фактические продажи) и forecast_points (прогноз) "
            "для заданного NetworkNode. Если LLM недоступен, используется скользящее среднее "
            "за 7 дней и в ответе устанавливается fallback=true."
        ),
        parameters=[
            OpenApiParameter(
                "node_id",
                int,
                OpenApiParameter.QUERY,
                required=True,
                description="ID NetworkNode для прогноза.",
            ),
            OpenApiParameter(
                "period",
                str,
                OpenApiParameter.QUERY,
                required=False,
                default="month",
                enum=["week", "month", "quarter"],
                description="Горизонт прогноза: week (7д), month (30д), quarter (90д).",
            ),
        ],
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Прогноз с историческими и предсказанными точками."),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Отсутствующие или некорректные параметры."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Требуется доступ сотрудника."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Узел не найден."),
        },
    )
    def get(self, request: Request) -> Response:
        from network.models import NetworkNode

        node_id_str = request.query_params.get("node_id", "")
        period = request.query_params.get("period", "month")

        if not node_id_str:
            return Response(
                {"detail": "node_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if period not in PERIOD_FORECAST_DAYS:
            return Response(
                {"detail": f"period must be one of: {list(PERIOD_FORECAST_DAYS.keys())}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            node_id = int(node_id_str)
        except ValueError:
            return Response(
                {"detail": "node_id must be an integer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = get_forecast(node_id, period)  # type: ignore[arg-type]
        except NetworkNode.DoesNotExist:
            return Response(
                {"detail": "Узел сети не найден."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                "node_id": result.node_id,
                "node_name": result.node_name,
                "period": result.period,
                "history_points": [{"date": p.date, "value": p.value} for p in result.history_points],
                "forecast_points": [{"date": p.date, "value": p.value} for p in result.forecast_points],
                "forecast_text": result.forecast_text,
                "fallback": result.fallback,
                "provider": result.provider,
                "latency_ms": result.latency_ms,
            }
        )
