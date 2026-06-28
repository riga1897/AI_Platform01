"""
Franchise analytics endpoints.

GET /api/v1/analytics/franchise-summary/ — aggregated KPIs per NetworkNode.
"""

from __future__ import annotations

from decimal import Decimal

from django.db.models import Avg, Count, DecimalField, F, Sum, Value
from django.db.models.functions import Coalesce
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from network.models import NetworkNode, Order, OrderItem
from network.permissions import IsActiveEmployee


class FranchiseSummaryView(APIView):
    """
    Aggregated KPIs per NetworkNode for franchise operators.

    GET /api/v1/analytics/franchise-summary/

    Returns per-node: revenue, order count, avg order value, top-3 products.
    Optionally filtered by node_id query param.
    """

    permission_classes = [IsActiveEmployee]

    @extend_schema(
        summary="Сводка показателей франчайзинговой сети",
        description=(
            "Возвращает агрегированные KPI для каждого NetworkNode: общая выручка, "
            "количество заказов, средний чек и топ-3 товара по количеству. "
            "Фильтр по конкретному узлу: ?node_id=<id>."
        ),
        parameters=[
            OpenApiParameter(
                name="node_id",
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Фильтрует результаты по конкретному NetworkNode по ID.",
            )
        ],
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Список объектов KPI по узлам."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Требуется доступ сотрудника."),
        },
    )
    def get(self, request: Request) -> Response:
        node_id = request.query_params.get("node_id")

        nodes_qs = NetworkNode.objects.all()
        if node_id:
            nodes_qs = nodes_qs.filter(pk=node_id)

        result = []
        for node in nodes_qs.order_by("hierarchy_level", "name"):
            orders = Order.objects.filter(
                seller_node=node,
                status__in=["CONFIRMED", "SHIPPED", "DELIVERED"],
            )
            agg = orders.aggregate(
                revenue=Coalesce(
                    Sum("total_amount"),
                    Value(Decimal("0"), output_field=DecimalField()),
                ),
                order_count=Count("id"),
                avg_order_value=Avg("total_amount"),
            )

            top_products_qs = (
                OrderItem.objects.filter(
                    order__seller_node=node,
                    order__status__in=["CONFIRMED", "SHIPPED", "DELIVERED"],
                )
                .values("product_id", "product__name")
                .annotate(total_qty=Sum("quantity"), total_revenue=Sum(F("quantity") * F("unit_price")))
                .order_by("-total_qty")[:3]
            )
            top_products = [
                {
                    "product_id": p["product_id"],
                    "product_name": p["product__name"],
                    "total_qty": p["total_qty"],
                    "total_revenue": float(p["total_revenue"] or 0),
                }
                for p in top_products_qs
            ]

            result.append(
                {
                    "node_id": node.pk,
                    "node_name": node.name,
                    "node_type": node.node_type,
                    "hierarchy_level": node.hierarchy_level,
                    "city": node.city,
                    "revenue": float(agg["revenue"] or 0),
                    "order_count": agg["order_count"],
                    "avg_order_value": float(agg["avg_order_value"] or 0),
                    "top_products": top_products,
                }
            )

        return Response({"nodes": result, "total": len(result)})
