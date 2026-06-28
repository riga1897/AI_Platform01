"""
B2B-дашборд: сводная информация для оптового покупателя.

GET /api/v1/b2b/dashboard/ — экономия, история RFQ, рекомендованный поставщик.
GET /api/v1/b2b/supplier-recommendation/?product_id=<id> — рекомендация поставщика.
"""

from __future__ import annotations

from decimal import Decimal

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from network.models import RFQ, Organization, Product, UserProfile
from network.permissions import IsEmployeeOrB2B
from network.services.b2b_pricing import get_b2b_price, recommend_supplier


class B2BDashboardView(APIView):
    """
    Сводный дашборд для B2B-покупателя.

    GET /api/v1/b2b/dashboard/

    Возвращает:
    - price_tier: ценовой уровень организации
    - savings_total: суммарная экономия (розница − оптовая) × кол-во по принятым RFQ
    - rfqs_summary: статистика заявок (pending/accepted/rejected/total)
    - recent_rfqs: последние 5 заявок
    - recommended_supplier: рекомендованный поставщик (None если нет товара)
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="B2B дашборд",
        description="Возвращает сводку для B2B-покупателя: ценовой тир, экономия, история RFQ.",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Данные B2B дашборда."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Только для B2B-пользователей."),
        },
    )
    def get(self, request: Request) -> Response:
        # is_staff проверяем до обращения к профилю — у суперпользователя профиля может не быть
        user_is_staff = getattr(request.user, "is_staff", False)

        profile = None
        try:
            profile = request.user.profile  # type: ignore[union-attr]
        except AttributeError:
            if not user_is_staff:
                return Response({"detail": "Нет профиля."}, status=status.HTTP_403_FORBIDDEN)

        # ADMIN получает доступ для демонстрации MVP; B2B — стандартный доступ
        is_admin = user_is_staff or (profile is not None and profile.account_type == UserProfile.AccountType.ADMIN)
        is_b2b_no_org = (
            profile is not None
            and profile.account_type == UserProfile.AccountType.B2B
            and profile.organization is None
        )
        is_b2b_with_org = (
            profile is not None
            and profile.account_type == UserProfile.AccountType.B2B
            and profile.organization is not None
            and profile.organization.is_active
        )
        if not (is_b2b_with_org or is_admin):
            if is_b2b_no_org:
                return Response(
                    {
                        "detail": "B2B-аккаунт не привязан к организации.",
                        "code": "no_organization",
                        "next_steps": "Обратитесь к администратору платформы, чтобы вас привязали к организации.",
                        "contact_admin": True,
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
            return Response(
                {"detail": "Дашборд доступен только для B2B-пользователей с активной организацией."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Для ADMIN без организации — используем первую организацию из БД (демо-режим)
        profile_org = profile.organization if profile is not None else None
        if is_admin and not profile_org:
            org = Organization.objects.first()
            if org is None:
                return Response(
                    {"detail": "В системе нет организаций для демонстрации."},
                    status=status.HTTP_404_NOT_FOUND,
                )
        else:
            org = profile_org  # type: ignore[assignment]

        tier = org.price_tier  # type: ignore[union-attr]
        tier_display = org.get_price_tier_display()  # type: ignore[attr-defined]

        rfqs_qs = (
            RFQ.objects.filter(buyer_org=org)
            .select_related("supplier_node")
            .prefetch_related("items__product")
            .order_by("-created_at")
        )

        pending = rfqs_qs.filter(status=RFQ.Status.SUBMITTED).count()
        accepted = rfqs_qs.filter(status=RFQ.Status.ACCEPTED).count()
        rejected = rfqs_qs.filter(status=RFQ.Status.REJECTED).count()
        total = rfqs_qs.count()

        savings_total = Decimal("0.00")
        for rfq in rfqs_qs.filter(status=RFQ.Status.ACCEPTED):
            for item in rfq.items.all():
                retail_price = item.product.price
                b2b = get_b2b_price(item.product, org)
                savings_total += (retail_price - b2b) * item.quantity

        recent_rfqs = []
        for rfq in rfqs_qs[:5]:
            recent_rfqs.append(
                {
                    "id": rfq.pk,
                    "supplier_node": rfq.supplier_node_id,
                    "supplier_node_name": rfq.supplier_node.name,
                    "status": rfq.status,
                    "status_display": rfq.get_status_display(),  # type: ignore[attr-defined]
                    "items_count": rfq.items.count(),
                    "created_at": rfq.created_at,
                }
            )

        # Рекомендованный поставщик: первый товар из последней незакрытой заявки
        recommended_supplier_data = None
        last_rfq = rfqs_qs.filter(status__in=[RFQ.Status.DRAFT, RFQ.Status.SUBMITTED]).first()
        if last_rfq:
            first_item = last_rfq.items.select_related("product__network_node").first()
            if first_item:
                from network.models import Inventory

                required_type = (
                    first_item.product.network_node.node_type if first_item.product.network_node_id else None
                )
                node = recommend_supplier(first_item.product, org, node_type=required_type)
                if node:
                    inv = Inventory.objects.filter(product=first_item.product, node=node).first()
                    qty = inv.quantity if inv else 0
                    recommended_supplier_data = {
                        "id": node.pk,
                        "name": node.name,
                        "node_type": node.node_type,
                        "node_type_display": node.get_node_type_display(),  # type: ignore[attr-defined]
                        "hierarchy_level": node.hierarchy_level,
                        "city": node.city,
                        "country": node.country,
                        "quantity_available": qty,
                        "explanation": f"Ближайший склад с остатком {qty} ед. для «{first_item.product.name}»",
                        "for_product": first_item.product.name,
                        "for_rfq_id": last_rfq.pk,
                    }

        return Response(
            {
                "organization": {
                    "id": org.pk,
                    "name": org.name,
                    "price_tier": tier,
                    "price_tier_display": tier_display,
                },
                "rfqs_summary": {
                    "total": total,
                    "pending": pending,
                    "accepted": accepted,
                    "rejected": rejected,
                },
                "savings_total": str(savings_total),
                "recent_rfqs": recent_rfqs,
                "recommended_supplier": recommended_supplier_data,
            }
        )


class SupplierRecommendationView(APIView):
    """
    Рекомендация поставщика для B2B-заявки.

    GET /api/v1/b2b/supplier-recommendation/?product_id=<id>
    """

    permission_classes = [IsEmployeeOrB2B]

    @extend_schema(
        summary="Рекомендовать поставщика для товара",
        description=(
            "Возвращает рекомендованный NetworkNode (поставщик) для указанного товара. "
            "Выбирает ближайший узел (наименьший hierarchy_level) с остатком > 0."
        ),
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Рекомендованный поставщик или null."),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Отсутствует product_id."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Товар не найден."),
        },
    )
    def get(self, request: Request) -> Response:
        product_id = request.query_params.get("product_id")
        if not product_id:
            return Response({"detail": "Параметр product_id обязателен."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            product = Product.objects.select_related("network_node").get(pk=product_id)
        except Product.DoesNotExist:
            return Response({"detail": "Товар не найден."}, status=status.HTTP_404_NOT_FOUND)

        try:
            profile = request.user.profile  # type: ignore[union-attr]
            org = profile.organization
        except AttributeError:
            org = None

        required_type = product.network_node.node_type if product.network_node_id else None
        node = recommend_supplier(product, org, node_type=required_type)  # type: ignore[arg-type]
        if node is None:
            return Response({"recommended_supplier": None})

        from network.models import Inventory

        inv = Inventory.objects.filter(product=product, node=node).first()
        quantity_available = inv.quantity if inv else 0

        return Response(
            {
                "recommended_supplier": {
                    "id": node.pk,
                    "name": node.name,
                    "node_type": node.node_type,
                    "node_type_display": node.get_node_type_display(),  # type: ignore[attr-defined]
                    "hierarchy_level": node.hierarchy_level,
                    "city": node.city,
                    "country": node.country,
                    "quantity_available": quantity_available,
                    "explanation": f"Ближайший склад с остатком {quantity_available} ед.",
                },
            }
        )
