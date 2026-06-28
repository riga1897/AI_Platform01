"""
ViewSet'ы для B2B-портала:
- SupplierCatalogViewSet — публичный каталог поставщиков
- RFQViewSet           — CRUD заявок на поставку + смена статуса
"""

from __future__ import annotations

import contextlib
from typing import Any

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from network.models import RFQ, Product, UserProfile
from network.permissions import IsEmployeeOrB2B
from network.serializers.catalog import SupplierCatalogProductSerializer
from network.serializers.rfq import (
    RFQSerializer,
    RFQStatusUpdateSerializer,
    RFQWriteSerializer,
)
from network.services.b2b_pricing import recommend_supplier


@extend_schema_view(
    list=extend_schema(
        summary="Каталог поставщиков",
        description=(
            "Публичный каталог товаров, доступных у поставщиков (NetworkNode). "
            "Возвращает все товары с остатком > 0 из всех узлов. "
            "Аутентификация не требуется."
        ),
        responses={status.HTTP_200_OK: SupplierCatalogProductSerializer(many=True)},
    ),
    retrieve=extend_schema(
        summary="Карточка товара из каталога поставщиков",
        description="Возвращает полные данные одного товара из каталога поставщиков.",
        responses={status.HTTP_200_OK: SupplierCatalogProductSerializer},
    ),
)
class SupplierCatalogViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Публичный каталог товаров поставщиков.

    Доступен без аутентификации.
    Возвращает продукты с остатком > 0 (есть в наличии у поставщиков).
    """

    permission_classes = [AllowAny]
    serializer_class = SupplierCatalogProductSerializer

    def get_queryset(self):
        qs = (
            Product.objects.select_related(
                "network_node__supplier__supplier__supplier",
                "category",
            )
            .filter(stock__gt=0)
            .order_by("network_node__name", "name")
        )
        params = self.request.query_params
        search = params.get("search")
        if search:
            qs = qs.filter(name__icontains=search)
        node_type = params.get("node_type")
        if node_type:
            qs = qs.filter(network_node__node_type=node_type)
        hierarchy_level = params.get("hierarchy_level")
        if hierarchy_level not in (None, ""):
            with contextlib.suppress(TypeError, ValueError):
                qs = qs.filter(network_node__hierarchy_level=int(hierarchy_level))
        return qs

    _MAX_DESCRIPTION_LENGTH = 5000

    @extend_schema(
        summary="Сохранить описание товара",
        description=(
            "Обновляет поле `description` товара. "
            "Принимает строку длиной до 5000 символов; пустая строка допустима (очищает описание). "
            "Требует аутентификации."
        ),
        request={"application/json": {"type": "object", "properties": {"description": {"type": "string", "maxLength": 5000}}}},
        responses={
            status.HTTP_200_OK: SupplierCatalogProductSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Описание превышает 5000 символов или не является строкой."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Товар не найден."),
        },
    )
    @action(detail=True, methods=["patch"], url_path="save-description", permission_classes=[IsAuthenticated])
    def save_description(self, request: Request, pk: str | None = None) -> Response:
        """Сохранить (или очистить) описание товара."""
        product = get_object_or_404(Product, pk=pk)
        description = request.data.get("description", "")
        if not isinstance(description, str):
            return Response(
                {"description": "Поле description должно быть строкой."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(description) > self._MAX_DESCRIPTION_LENGTH:
            return Response(
                {"description": f"Описание не должно превышать {self._MAX_DESCRIPTION_LENGTH} символов."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        product.description = description
        product.save(update_fields=["description"])
        return Response(
            SupplierCatalogProductSerializer(product, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# RFQ status-transition tables, keyed by actor role
# ---------------------------------------------------------------------------

_BUYER_TRANSITIONS: dict[str, list[str]] = {
    RFQ.Status.DRAFT: [RFQ.Status.SUBMITTED, RFQ.Status.CANCELLED],
    RFQ.Status.SUBMITTED: [RFQ.Status.CANCELLED],
    RFQ.Status.ACCEPTED: [],
    RFQ.Status.REJECTED: [],
    RFQ.Status.CANCELLED: [],
}

_SUPPLIER_TRANSITIONS: dict[str, list[str]] = {
    RFQ.Status.DRAFT: [],
    RFQ.Status.SUBMITTED: [RFQ.Status.ACCEPTED, RFQ.Status.REJECTED, RFQ.Status.CANCELLED],
    RFQ.Status.ACCEPTED: [],
    RFQ.Status.REJECTED: [],
    RFQ.Status.CANCELLED: [],
}

_ADMIN_TRANSITIONS: dict[str, list[str]] = {
    RFQ.Status.DRAFT: [RFQ.Status.SUBMITTED, RFQ.Status.CANCELLED],
    RFQ.Status.SUBMITTED: [RFQ.Status.ACCEPTED, RFQ.Status.REJECTED, RFQ.Status.CANCELLED],
    RFQ.Status.ACCEPTED: [],
    RFQ.Status.REJECTED: [],
    RFQ.Status.CANCELLED: [],
}


def _actor_role(user: Any) -> str:
    """Determines actor role: 'admin', 'supplier', or 'buyer'."""
    if user.is_staff:
        return "admin"
    try:
        account_type = user.profile.account_type
    except AttributeError:
        return "buyer"
    if account_type == "ADMIN":
        return "admin"
    if account_type == "EMPLOYEE":
        return "supplier"
    return "buyer"


@extend_schema_view(
    list=extend_schema(
        summary="Список заявок на поставку",
        description=(
            "Возвращает заявки (RFQ), доступные текущему пользователю. "
            "Покупатели видят свои заявки; поставщики (сотрудники узла) — входящие заявки для своего узла; "
            "администраторы видят все. Требует роли EMPLOYEE, B2B или admin."
        ),
        responses={status.HTTP_200_OK: RFQSerializer(many=True)},
    ),
    create=extend_schema(
        summary="Создать заявку на поставку",
        description=(
            "Создаёт новую заявку на поставку (RFQ) с опциональными позициями. "
            "Требует роли B2B, EMPLOYEE или admin. "
            "Для B2B-пользователей buyer_org автоматически устанавливается в их собственную организацию."
        ),
        request=RFQWriteSerializer,
        responses={status.HTTP_201_CREATED: RFQSerializer},
        examples=[
            OpenApiExample(
                "Create RFQ request",
                value={
                    "supplier_node": 1,
                    "buyer_org": 2,
                    "status": "DRAFT",
                    "note": "Срочная поставка",
                    "items": [
                        {"product": 1, "quantity": 10, "unit_price": "5000.00"},
                    ],
                },
                request_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        summary="Получить заявку на поставку",
        description="Возвращает полные данные одной заявки, включая все позиции.",
        responses={status.HTTP_200_OK: RFQSerializer},
    ),
    update=extend_schema(
        summary="Обновить заявку на поставку",
        description="Полностью заменяет заявку. Разрешено только в статусе DRAFT.",
        request=RFQWriteSerializer,
        responses={status.HTTP_200_OK: RFQSerializer},
    ),
    partial_update=extend_schema(
        summary="Частично обновить заявку на поставку",
        description="Обновляет одно или несколько полей заявки. Разрешено только в статусе DRAFT.",
        request=RFQWriteSerializer,
        responses={status.HTTP_200_OK: RFQSerializer},
    ),
    destroy=extend_schema(
        summary="Удалить заявку на поставку",
        description="Безвозвратно удаляет заявку. Разрешено только в статусе DRAFT или CANCELLED.",
        responses={status.HTTP_204_NO_CONTENT: None},
    ),
)
class RFQViewSet(viewsets.ModelViewSet):
    """
    ViewSet для CRUD операций с заявками на поставку (RFQ).

    Права доступа:
    - Все действия: только EMPLOYEE, B2B или admin (CUSTOMER заблокирован).
    - Создание B2B: buyer_org принудительно привязывается к собственной организации.
    - Смена статуса: роле-зависимые переходы
      (покупатель — submit/cancel; поставщик — accept/reject/cancel; admin — все).
    """

    permission_classes = [IsEmployeeOrB2B]

    def get_serializer_class(self) -> type[BaseSerializer[Any]]:
        if self.action in ("create", "update", "partial_update"):
            return RFQWriteSerializer
        return RFQSerializer

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Override list to return structured 403 for B2B users without an organization."""
        if request.user.is_authenticated and not request.user.is_staff:
            try:
                profile = request.user.profile  # type: ignore[union-attr]
                if profile.account_type == UserProfile.AccountType.B2B and not profile.organization_id:
                    return Response(
                        {
                            "detail": "B2B-аккаунт не привязан к организации.",
                            "code": "no_organization",
                            "next_steps": "Обратитесь к администратору платформы, чтобы вас привязали к организации.",
                            "contact_admin": True,
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )
            except AttributeError:
                pass
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return RFQ.objects.none()

        if user.is_staff:
            return RFQ.objects.select_related("supplier_node", "buyer_org", "buyer_user").prefetch_related(
                "items__product"
            )

        try:
            profile = user.profile  # type: ignore[union-attr]
        except AttributeError:
            return RFQ.objects.none()

        if profile.account_type in ("ADMIN",):
            return RFQ.objects.select_related("supplier_node", "buyer_org", "buyer_user").prefetch_related(
                "items__product"
            )

        if profile.account_type in ("EMPLOYEE",) and profile.node_id:
            return (
                RFQ.objects.filter(supplier_node_id=profile.node_id)
                .select_related("supplier_node__supplier__supplier__supplier", "buyer_org", "buyer_user")
                .prefetch_related("items__product")
            )

        if profile.account_type == "B2B" and profile.organization_id:
            return (
                RFQ.objects.filter(buyer_org_id=profile.organization_id)
                .select_related("supplier_node__supplier__supplier__supplier", "buyer_org", "buyer_user")
                .prefetch_related("items__product")
            )

        return RFQ.objects.none()

    def perform_create(self, serializer: BaseSerializer) -> None:
        """
        Сохраняет RFQ, принудительно устанавливая buyer_user.
        Для B2B-пользователей buyer_org берётся из профиля (предотвращает подмену организации).
        Если supplier_node не передан, автоматически определяется через recommend_supplier
        на основе первого товара в items.
        """
        user = self.request.user
        try:
            profile = user.profile  # type: ignore[union-attr]
        except AttributeError:
            profile = None

        # Авто-рекомендация поставщика, если supplier_node не задан явно
        kwargs: dict = {}
        if not serializer.validated_data.get("supplier_node"):
            items_data = serializer.validated_data.get("items", [])
            if items_data:
                first_product = items_data[0].get("product")
                org = profile.organization if (profile and profile.account_type == "B2B") else None
                if first_product:
                    node = recommend_supplier(first_product, org)  # type: ignore[arg-type]
                    if node:
                        kwargs["supplier_node"] = node

        if profile and profile.account_type == "B2B":
            if not profile.organization:
                raise DRFValidationError({"buyer_org": "B2B-пользователь не привязан к организации."})
            # Если supplier_node так и не определён — возвращаем понятную ошибку
            if not serializer.validated_data.get("supplier_node") and not kwargs.get("supplier_node"):
                raise DRFValidationError(
                    {
                        "supplier_node": (
                            "Поставщик не указан и не может быть определён автоматически: "
                            "нет поставщиков с остатком для указанных товаров. "
                            "Укажите supplier_node явно."
                        )
                    }
                )
            serializer.save(buyer_user=user, buyer_org=profile.organization, **kwargs)
        else:
            if not serializer.validated_data.get("supplier_node") and not kwargs.get("supplier_node"):
                raise DRFValidationError(
                    {
                        "supplier_node": (
                            "Поставщик не указан и не может быть определён автоматически. Укажите supplier_node явно."
                        )
                    }
                )
            serializer.save(buyer_user=user, **kwargs)

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        instance = self.get_object()
        if instance.status not in (RFQ.Status.DRAFT,):
            return Response(
                {"detail": "Редактирование разрешено только для заявок в статусе DRAFT."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().update(request, *args, **kwargs)

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        instance = self.get_object()
        if instance.status not in (RFQ.Status.DRAFT, RFQ.Status.CANCELLED):
            return Response(
                {"detail": "Удаление разрешено только для заявок в статусе DRAFT или CANCELLED."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)

    @extend_schema(
        summary="Принять заявку на поставку",
        description="Ярлык: поставщик или администратор принимает заявку в статусе SUBMITTED.",
        responses={
            status.HTTP_200_OK: RFQSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Недопустимый переход статуса."),
        },
    )
    @action(detail=True, methods=["post"], url_path="accept", permission_classes=[IsEmployeeOrB2B])
    def accept(self, request: Request, pk: str | None = None) -> Response:
        """Принять заявку RFQ (ярлык для поставщика/администратора)."""
        rfq = self.get_object()
        role = _actor_role(request.user)
        if role == "buyer":
            return Response(
                {"detail": "Покупатель не может принимать заявки."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if role == "admin":
            allowed = _ADMIN_TRANSITIONS.get(rfq.status, [])
        else:
            allowed = _SUPPLIER_TRANSITIONS.get(rfq.status, [])
        if RFQ.Status.ACCEPTED not in allowed:
            return Response(
                {"detail": f"Нельзя принять заявку со статусом '{rfq.get_status_display()}'."},  # type: ignore[attr-defined]
                status=status.HTTP_400_BAD_REQUEST,
            )
        rfq.status = RFQ.Status.ACCEPTED
        rfq.save(update_fields=["status", "updated_at"])
        return Response(RFQSerializer(rfq, context={"request": request}).data)

    @extend_schema(
        summary="Отклонить заявку на поставку",
        description="Ярлык: поставщик или администратор отклоняет заявку в статусе SUBMITTED.",
        responses={
            status.HTTP_200_OK: RFQSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Недопустимый переход статуса."),
        },
    )
    @action(detail=True, methods=["post"], url_path="reject", permission_classes=[IsEmployeeOrB2B])
    def reject(self, request: Request, pk: str | None = None) -> Response:
        """Отклонить заявку RFQ (ярлык для поставщика/администратора)."""
        rfq = self.get_object()
        role = _actor_role(request.user)
        if role == "buyer":
            return Response(
                {"detail": "Покупатель не может отклонять заявки."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if role == "admin":
            allowed = _ADMIN_TRANSITIONS.get(rfq.status, [])
        else:
            allowed = _SUPPLIER_TRANSITIONS.get(rfq.status, [])
        if RFQ.Status.REJECTED not in allowed:
            return Response(
                {"detail": f"Нельзя отклонить заявку со статусом '{rfq.get_status_display()}'."},  # type: ignore[attr-defined]
                status=status.HTTP_400_BAD_REQUEST,
            )
        rfq.status = RFQ.Status.REJECTED
        rfq.save(update_fields=["status", "updated_at"])
        return Response(RFQSerializer(rfq, context={"request": request}).data)

    @extend_schema(
        summary="Установить статус заявки на поставку",
        description=(
            "Изменяет статус заявки. Допустимые переходы по роли:\n"
            "- Покупатель (B2B): DRAFT → SUBMITTED, CANCELLED; SUBMITTED → CANCELLED\n"
            "- Поставщик (EMPLOYEE): SUBMITTED → ACCEPTED, REJECTED, CANCELLED\n"
            "- Администратор: DRAFT → SUBMITTED, CANCELLED; SUBMITTED → ACCEPTED, REJECTED, CANCELLED"
        ),
        request=RFQStatusUpdateSerializer,
        responses={
            status.HTTP_200_OK: RFQSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Недопустимый переход или некорректные данные."),
        },
        examples=[
            OpenApiExample(
                "Supplier accepts",
                value={"status": "ACCEPTED", "supplier_note": "Принимаем, доставка через 3 дня."},
                request_only=True,
            ),
            OpenApiExample(
                "Buyer submits",
                value={"status": "SUBMITTED"},
                request_only=True,
            ),
        ],
    )
    @action(detail=True, methods=["post"], url_path="set-status", permission_classes=[IsEmployeeOrB2B])
    def set_status(self, request: Request, pk: str | None = None) -> Response:
        """Смена статуса RFQ с проверкой допустимых переходов по роли актора."""
        rfq = self.get_object()
        serializer = RFQStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data["status"]
        supplier_note = serializer.validated_data.get("supplier_note", "")

        role = _actor_role(request.user)
        if role == "admin":
            transitions = _ADMIN_TRANSITIONS
        elif role == "supplier":
            transitions = _SUPPLIER_TRANSITIONS
        else:
            transitions = _BUYER_TRANSITIONS

        allowed = transitions.get(rfq.status, [])
        if new_status not in allowed:
            return Response(
                {
                    "detail": (
                        f"Переход из '{rfq.get_status_display()}' в '{new_status}' "  # type: ignore[attr-defined]
                        f"недопустим для вашей роли ({role}). "
                        f"Доступные переходы: {allowed or 'нет'}."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        rfq.status = new_status
        if supplier_note:
            rfq.supplier_note = supplier_note
        rfq.save(update_fields=["status", "supplier_note", "updated_at"])

        out_serializer = RFQSerializer(rfq, context={"request": request})
        return Response(out_serializer.data)
