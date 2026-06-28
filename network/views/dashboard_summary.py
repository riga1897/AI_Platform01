"""
GET /api/v1/analytics/dashboard-summary/

Честные счётчики и агрегаты из БД для главного дашборда.
Доступен только admin/employee (IsActiveEmployee).

Счётчики:
- users_total     — COUNT(*) пользователей
- orders_total    — COUNT(*) заказов
- suppliers_total — узлы-поставщики (NetworkNode с clients)
- products_total  — COUNT(*) товаров

Агрегаты (графики):
- orders_by_month — [{month, count, revenue}] за последние 6 месяцев
- top_cities      — [{city, count}] TOP-5 городов по числу заказов

При недоступности любой модели счётчик/список возвращает 0/[] без ошибки 500.
"""

from __future__ import annotations

import datetime
import logging

from django.contrib.auth.models import User
from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from network.models import NetworkNode, Order, Product
from network.permissions import IsActiveEmployee

logger = logging.getLogger(__name__)


def _safe_count(queryset_fn: object) -> int:
    """Возвращает COUNT(*) заданного queryset-callable или 0 при любой ошибке.

    При исключении пишет WARNING в лог, чтобы сохранить наблюдаемость
    без возврата 500 в продакшне.
    """
    try:
        return queryset_fn()  # type: ignore[operator,no-any-return]
    except Exception as exc:
        logger.warning("dashboard_summary: count failed, returning 0. Error: %s", exc)
        return 0


def _safe_list(aggregate_fn: object) -> list:
    """Возвращает результат агрегации или [] при любой ошибке."""
    try:
        return aggregate_fn()  # type: ignore[operator,no-any-return]
    except Exception as exc:
        logger.warning("dashboard_summary: aggregate failed, returning []. Error: %s", exc)
        return []


def _orders_by_month() -> list[dict]:
    """Агрегат заказов по месяцам за последние 6 календарных месяцев.

    Отсекаем от 1-го числа месяца, который был 5 месяцев назад (итого 6 месяцев
    включая текущий), чтобы избежать расхождений на границах месяцев при
    использовании timedelta.
    """
    now = timezone.now()
    # Первый день месяца, с которого начинается 6-месячное окно
    start_month = (now.replace(day=1) - datetime.timedelta(days=1)).replace(day=1)
    for _ in range(4):
        start_month = (start_month - datetime.timedelta(days=1)).replace(day=1)
    qs = (
        Order.objects.filter(created_at__gte=start_month)
        .annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(count=Count("id"), revenue=Sum("total_amount"))
        .order_by("month")
    )
    return [
        {
            "month": item["month"].strftime("%Y-%m"),
            "count": item["count"],
            "revenue": float(item["revenue"] or 0),
        }
        for item in qs
    ]


def _top_cities() -> list[dict]:
    """TOP-5 городов по количеству заказов (GROUP BY seller_node__city).

    При равном count вторичная сортировка по city обеспечивает
    детерминированный порядок.
    """
    qs = (
        Order.objects.values("seller_node__city")
        .annotate(count=Count("id"))
        .order_by("-count", "seller_node__city")[:5]
    )
    return [
        {
            "city": item["seller_node__city"] or "—",
            "count": item["count"],
        }
        for item in qs
    ]


class DashboardSummaryView(APIView):
    """
    GET /api/v1/analytics/dashboard-summary/

    Возвращает счётчики и агрегаты для главного дашборда:
    - ``users_total``     — все пользователи в системе.
    - ``orders_total``    — все заказы.
    - ``suppliers_total`` — узлы-поставщики (NetworkNode с clients).
    - ``products_total``  — товары в каталоге.
    - ``orders_by_month`` — [{month, count, revenue}] за последние 6 месяцев.
    - ``top_cities``      — [{city, count}] TOP-5 городов по числу заказов.

    При недоступности любой модели значение = 0 или [] (без ошибки 500).
    """

    permission_classes = [IsActiveEmployee]

    @extend_schema(
        summary="Сводные счётчики и агрегаты дашборда",
        description=(
            "Возвращает COUNT(*)-счётчики и агрегаты для административного дашборда: "
            "пользователи, заказы, узлы-поставщики, товары; "
            "заказы и выручка по месяцам (6 мес.), TOP-5 городов по заказам. "
            "Доступ: только администратор или сотрудник. "
            "Каждый счётчик/список безопасно возвращает 0/[], если модель недоступна."
        ),
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Сводные данные дашборда."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Требуется доступ сотрудника."),
        },
    )
    def get(self, request: Request) -> Response:
        return Response(
            {
                "users_total": _safe_count(User.objects.count),
                "orders_total": _safe_count(Order.objects.count),
                "suppliers_total": _safe_count(
                    lambda: NetworkNode.objects.filter(clients__isnull=False).distinct().count()
                ),
                "products_total": _safe_count(Product.objects.count),
                "orders_by_month": _safe_list(_orders_by_month),
                "top_cities": _safe_list(_top_cities),
            }
        )
