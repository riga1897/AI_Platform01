"""
Сетевая аналитика спроса — обезличенные сигналы из вишлистов.

GET /api/v1/analytics/demand-signals/

Доступ только admin/employee (IsActiveEmployee).
Никаких user_id ни прямо, ни косвенно. Жёсткий k-anonymity (минимум 5
уникальных пользователей в агрегате — нижняя граница не ослабляется
через query-параметр).
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.db.models import Avg, Count, DecimalField, Q, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from electronics_network.config import app_settings
from network.models import WishlistItem
from network.permissions import IsActiveEmployee

_MAX_WINDOW_DAYS = 365
_HARD_MIN_COUNT_FLOOR = 5


def _parse_int(value: object, default: int, min_value: int, max_value: int) -> int:
    """Парсит query-параметр в int и кламп-ит к [min_value, max_value].

    Кламп применяется и к default (на случай, если в env проставлено
    значение вне границ — например, DEMAND_SIGNAL_WINDOW_DAYS=999).
    """
    if value in (None, ""):
        n = default
    else:
        try:
            n = int(value)
        except (TypeError, ValueError):
            n = default
    return max(min_value, min(max_value, n))


class DemandSignalsView(APIView):
    """
    GET /api/v1/analytics/demand-signals/

    Query params:
        window_days — окно агрегации (1..365), по умолчанию из конфига (30).
        limit — максимум строк (1..max_limit из конфига), по умолчанию 50.
        min_count — нижний порог k-anonymity. Не ниже 5 (хард-флор на view).

    Учёт только:
        - WishlistItem.status == WANT
        - Wishlist.consent_aggregate_demand == True
        - WishlistItem.product__isnull == False
        - WishlistItem.created_at >= now - window_days

    Никогда не возвращаем `user_id` или поля, по которым его можно восстановить
    (например, заметки). Города собираем как уникальный список без привязки к
    конкретному пользователю.
    """

    permission_classes = [IsActiveEmployee]

    @extend_schema(
        summary="Сигналы спроса по сети из вишлистов",
        description=(
            "Возвращает анонимизированные агрегаты по товарам из всех вишлистов с согласием: "
            "matched_users (кол-во уникальных), high_priority_share, avg_target_price, "
            "cities (дедуплицировано, без user_id). Жёсткий k-анонимный порог — 5 пользователей."
        ),
        parameters=[
            OpenApiParameter(
                name="window_days",
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description=f"Окно агрегации в днях (1..{_MAX_WINDOW_DAYS}).",
            ),
            OpenApiParameter(
                name="limit",
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Максимальное количество строк в ответе (1..max из конфига).",
            ),
            OpenApiParameter(
                name="min_count",
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    f"k-анонимный порог (>= {_HARD_MIN_COUNT_FLOOR}). "
                    "Меньшие значения автоматически приводятся к жёсткому порогу."
                ),
            ),
        ],
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Агрегированные сигналы спроса."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Требуется доступ сотрудника."),
        },
    )
    def get(self, request: Request) -> Response:
        window_days = _parse_int(
            request.query_params.get("window_days"),
            default=app_settings.demand_signal_window_days,
            min_value=1,
            max_value=_MAX_WINDOW_DAYS,
        )
        limit = _parse_int(
            request.query_params.get("limit"),
            default=50,
            min_value=1,
            max_value=app_settings.demand_signal_max_limit,
        )
        # Хард-флор: даже если кто-то задаст 1, на view всё равно >= 5.
        requested_min = _parse_int(
            request.query_params.get("min_count"),
            default=app_settings.demand_signal_min_count,
            min_value=1,
            max_value=10_000,
        )
        min_count = max(requested_min, _HARD_MIN_COUNT_FLOOR)

        since = timezone.now() - timedelta(days=window_days)

        base_qs = WishlistItem.objects.filter(
            status=WishlistItem.Status.WANT,
            wishlist__consent_aggregate_demand=True,
            created_at__gte=since,
        )

        unmatched_items_count = base_qs.filter(product__isnull=True).count()

        matched_qs = base_qs.filter(product__isnull=False)

        # Группируем по product, считаем уникальных пользователей и метрики.
        # avg_target_price считаем только по позициям с price > 0,
        # чтобы дефолтные нули не занижали среднее.
        agg_qs = (
            matched_qs.values("product_id", "product__name", "product__currency")
            .annotate(
                matched_users=Count("wishlist__user_id", distinct=True),
                high_priority_count=Count(
                    "id",
                    filter=Q(priority=WishlistItem.Priority.HIGH),
                ),
                total_count=Count("id"),
                avg_target_price=Coalesce(
                    Avg("price", filter=Q(price__gt=0)),
                    Value(Decimal("0"), output_field=DecimalField(max_digits=12, decimal_places=2)),
                ),
            )
            .filter(matched_users__gte=min_count)
            .order_by("-matched_users", "product__name")[:limit]
        )

        rows: list[dict] = []
        for row in agg_qs:
            cities = sorted(
                {
                    city
                    for city in matched_qs.filter(product_id=row["product_id"])
                    .values_list("wishlist__user__profile__node__city", flat=True)
                    .distinct()
                    if city
                }
            )
            high_share = float(row["high_priority_count"]) / float(row["total_count"]) if row["total_count"] else 0.0
            rows.append(
                {
                    "product_id": row["product_id"],
                    "product_name": row["product__name"],
                    "matched_users": row["matched_users"],
                    "high_priority_share": round(high_share, 4),
                    "avg_target_price": float(row["avg_target_price"] or 0),
                    "currency": row["product__currency"],
                    "cities": cities,
                    "window_days": window_days,
                }
            )

        return Response(
            {
                "results": rows,
                "total": len(rows),
                "window_days": window_days,
                "min_count": min_count,
                "unmatched_items_count": unmatched_items_count,
            }
        )
