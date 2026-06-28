"""ViewSet'ы для заказов и заявок на возврат."""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.serializers import BaseSerializer

from network.filters import OrderFilter, ReturnRequestFilter
from network.models import Order, ReturnRequest
from network.permissions import IsActiveEmployee
from network.serializers import (
    OrderSerializer,
    OrderWriteSerializer,
    ReturnRequestSerializer,
    ReturnRequestWriteSerializer,
)
from network.utils.helpers import get_employee_node_ids


@extend_schema_view(
    list=extend_schema(
        summary="Список заказов",
        description=(
            "Возвращает список всех заказов. "
            "Поддерживает фильтрацию по узлу продавца, покупателю, статусу и диапазону дат."
        ),
        responses={status.HTTP_200_OK: OrderSerializer(many=True)},
        examples=[
            OpenApiExample(
                "Order list response",
                value=[
                    {
                        "id": 1,
                        "buyer": 3,
                        "seller_node": 2,
                        "seller_node_name": "Розничная сеть Центр",
                        "status": "CONFIRMED",
                        "status_display": "Подтверждён",
                        "total_amount": "99990.00",
                        "currency": "RUB",
                        "note": "",
                        "items": [
                            {
                                "id": 1,
                                "product": 1,
                                "product_name": "iPhone 15 Pro",
                                "quantity": 1,
                                "unit_price": "99990.00",
                                "line_total": "99990.00",
                            },
                        ],
                        "created_at": "2024-03-01T10:00:00Z",
                        "updated_at": "2024-03-01T10:05:00Z",
                    },
                ],
                response_only=True,
            ),
        ],
    ),
    create=extend_schema(
        summary="Создать заказ",
        description=(
            "Создаёт новую запись заголовка заказа. "
            "seller_node должен быть действующим узлом сети, а buyer — зарегистрированным пользователем. "
            "Позиции заказа (OrderItem) не включаются в этот запрос и добавляются через интерфейс администратора."
        ),
        request=OrderWriteSerializer,
        responses={status.HTTP_201_CREATED: OrderWriteSerializer},
        examples=[
            OpenApiExample(
                "Create order request",
                value={
                    "seller_node": 2,
                    "buyer": 3,
                    "status": "PENDING",
                    "total_amount": "99990.00",
                    "currency": "RUB",
                    "note": "Срочный заказ",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Create order response",
                value={
                    "id": 10,
                    "seller_node": 2,
                    "buyer": 3,
                    "status": "PENDING",
                    "total_amount": "99990.00",
                    "currency": "RUB",
                    "note": "Срочный заказ",
                },
                response_only=True,
                status_codes=["201"],
            ),
        ],
    ),
    retrieve=extend_schema(
        summary="Получить заказ",
        description="Возвращает полные данные одного заказа, включая все позиции и информацию о покупателе.",
        responses={status.HTTP_200_OK: OrderSerializer},
    ),
    update=extend_schema(
        summary="Обновить заказ",
        description=(
            "Полностью заменяет запись заголовка заказа. "
            "Принимаемые поля: seller_node, buyer, status, total_amount, currency, note."
        ),
        request=OrderWriteSerializer,
        responses={status.HTTP_200_OK: OrderWriteSerializer},
    ),
    partial_update=extend_schema(
        summary="Частично обновить заказ",
        description="Обновляет одно или несколько полей заказа без полной замены записи.",
        request=OrderWriteSerializer,
        responses={status.HTTP_200_OK: OrderWriteSerializer},
        examples=[
            OpenApiExample(
                "Update order status",
                value={"status": "SHIPPED"},
                request_only=True,
            ),
        ],
    ),
    destroy=extend_schema(
        summary="Удалить заказ",
        description="Безвозвратно удаляет заказ и все его позиции.",
        responses={status.HTTP_204_NO_CONTENT: None},
    ),
)
class OrderViewSet(viewsets.ModelViewSet):
    """ViewSet для CRUD операций с заказами."""

    queryset = Order.objects.select_related("seller_node", "buyer").prefetch_related("items__product")
    permission_classes = [IsActiveEmployee]
    filterset_class = OrderFilter

    def get_queryset(self):  # type: ignore[override]
        qs = super().get_queryset()
        node_ids = get_employee_node_ids(self.request.user)
        if node_ids is not None:
            qs = qs.filter(seller_node_id__in=node_ids)
        return qs

    def get_serializer_class(self) -> type[BaseSerializer[Any]]:
        if self.action in ("create", "update", "partial_update"):
            return OrderWriteSerializer
        return OrderSerializer


@extend_schema_view(
    list=extend_schema(
        summary="Список заявок на возврат",
        description=(
            "Возвращает список всех заявок на возврат. "
            "Поддерживает фильтрацию по товару, узлу, покупателю, заказу и статусу. "
            "Допустимые значения причины: DEFECT, NOT_AS_DESCRIBED, CHANGED_MIND, WARRANTY, OTHER."
        ),
        responses={status.HTTP_200_OK: ReturnRequestSerializer(many=True)},
        examples=[
            OpenApiExample(
                "Return request list response",
                value=[
                    {
                        "id": 1,
                        "order": 1,
                        "product": 1,
                        "product_name": "iPhone 15 Pro",
                        "buyer": 3,
                        "node": 2,
                        "reason": "DEFECT",
                        "reason_display": "Брак / заводской дефект",
                        "status": "PENDING",
                        "status_display": "На рассмотрении",
                        "description": "Экран перестал работать через 3 дня.",
                        "resolution_note": "",
                        "created_at": "2024-03-05T09:00:00Z",
                        "updated_at": "2024-03-05T09:00:00Z",
                    },
                ],
                response_only=True,
            ),
        ],
    ),
    create=extend_schema(
        summary="Создать заявку на возврат",
        description=(
            "Открывает новую заявку на возврат приобретённого товара. "
            "Заявка должна ссылаться на действующий заказ и товар. "
            "Допустимые значения причины: DEFECT, NOT_AS_DESCRIBED, CHANGED_MIND, WARRANTY, OTHER."
        ),
        request=ReturnRequestWriteSerializer,
        responses={status.HTTP_201_CREATED: ReturnRequestWriteSerializer},
        examples=[
            OpenApiExample(
                "Create return request",
                value={
                    "order": 1,
                    "product": 1,
                    "buyer": 3,
                    "node": 2,
                    "reason": "DEFECT",
                    "description": "Устройство не включается.",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Create return request response",
                value={
                    "id": 7,
                    "order": 1,
                    "product": 1,
                    "buyer": 3,
                    "node": 2,
                    "reason": "DEFECT",
                    "status": "PENDING",
                    "description": "Устройство не включается.",
                    "resolution_note": "",
                },
                response_only=True,
                status_codes=["201"],
            ),
        ],
    ),
    retrieve=extend_schema(
        summary="Получить заявку на возврат",
        description="Возвращает данные одной заявки на возврат, включая информацию о заказе и товаре.",
        responses={status.HTTP_200_OK: ReturnRequestSerializer},
    ),
    update=extend_schema(
        summary="Обновить заявку на возврат",
        description="Полностью заменяет запись заявки на возврат.",
        request=ReturnRequestWriteSerializer,
        responses={status.HTTP_200_OK: ReturnRequestWriteSerializer},
    ),
    partial_update=extend_schema(
        summary="Частично обновить заявку на возврат",
        description="Обновляет одно или несколько полей заявки на возврат (например, изменить статус на APPROVED).",
        request=ReturnRequestWriteSerializer,
        responses={status.HTTP_200_OK: ReturnRequestWriteSerializer},
        examples=[
            OpenApiExample(
                "Approve return request",
                value={"status": "APPROVED", "resolution_note": "Замена одобрена."},
                request_only=True,
            ),
        ],
    ),
    destroy=extend_schema(
        summary="Удалить заявку на возврат",
        description="Безвозвратно удаляет заявку на возврат.",
        responses={status.HTTP_204_NO_CONTENT: None},
    ),
)
class ReturnRequestViewSet(viewsets.ModelViewSet):
    """ViewSet для управления заявками на возврат."""

    queryset = ReturnRequest.objects.select_related("product", "node", "buyer", "order")
    permission_classes = [IsActiveEmployee]
    filterset_class = ReturnRequestFilter

    def get_queryset(self):  # type: ignore[override]
        qs = super().get_queryset()
        node_ids = get_employee_node_ids(self.request.user)
        if node_ids is not None:
            qs = qs.filter(node_id__in=node_ids)
        return qs

    def get_serializer_class(self) -> type[BaseSerializer[Any]]:
        if self.action in ("create", "update", "partial_update"):
            return ReturnRequestWriteSerializer
        return ReturnRequestSerializer
