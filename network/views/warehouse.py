"""ViewSet'ы для складского учёта: остатки и движения товара."""

from __future__ import annotations

from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.request import Request
from rest_framework.response import Response

from network.filters import InventoryFilter
from network.models import Inventory, StockMovement
from network.permissions import IsActiveEmployee
from network.serializers import InventorySerializer, StockMovementSerializer
from network.utils.helpers import get_employee_node_ids


@extend_schema_view(
    list=extend_schema(
        summary="Список записей об остатках",
        description=(
            "Возвращает список записей об остатках с текущими уровнями запасов "
            "для каждого товара в каждом узле сети. Поддерживает фильтрацию по узлу и товару."
        ),
        responses={status.HTTP_200_OK: InventorySerializer(many=True)},
        examples=[
            OpenApiExample(
                "Inventory list response",
                value=[
                    {
                        "id": 1,
                        "node": 2,
                        "node_name": "Магазин Центральный",
                        "product": 1,
                        "product_name": "iPhone 15 Pro",
                        "quantity": 15,
                        "min_stock_level": 5,
                        "is_low_stock": False,
                    },
                    {
                        "id": 2,
                        "node": 2,
                        "node_name": "Магазин Центральный",
                        "product": 2,
                        "product_name": "Samsung Galaxy S24",
                        "quantity": 3,
                        "min_stock_level": 5,
                        "is_low_stock": True,
                    },
                ],
                response_only=True,
            ),
        ],
    ),
    create=extend_schema(
        summary="Создать запись об остатках",
        description=("Создаёт новую запись об остатках, связывающую товар с узлом сети и начальным количеством."),
        request=InventorySerializer,
        responses={status.HTTP_201_CREATED: InventorySerializer},
        examples=[
            OpenApiExample(
                "Create inventory record",
                value={"node": 3, "product": 5, "quantity": 50, "min_stock_level": 10},
                request_only=True,
            ),
            OpenApiExample(
                "Create inventory record response",
                value={
                    "id": 12,
                    "node": 3,
                    "node_name": "Склад Юг",
                    "product": 5,
                    "product_name": "Samsung Galaxy S24",
                    "quantity": 50,
                    "min_stock_level": 10,
                    "is_low_stock": False,
                },
                response_only=True,
                status_codes=["201"],
            ),
        ],
    ),
    retrieve=extend_schema(
        summary="Получить запись об остатках",
        description="Возвращает текущие данные об остатках конкретного товара в конкретном узле сети.",
        responses={status.HTTP_200_OK: InventorySerializer},
    ),
    update=extend_schema(
        summary="Обновить запись об остатках",
        description="Полностью заменяет запись об остатках (например, для корректировки количества).",
        request=InventorySerializer,
        responses={status.HTTP_200_OK: InventorySerializer},
    ),
    partial_update=extend_schema(
        summary="Частично обновить запись об остатках",
        description="Обновляет одно или несколько полей записи об остатках без полной замены.",
        request=InventorySerializer,
        responses={status.HTTP_200_OK: InventorySerializer},
        examples=[
            OpenApiExample(
                "Adjust stock level",
                value={"quantity": 42},
                request_only=True,
            ),
        ],
    ),
    destroy=extend_schema(
        summary="Удалить запись об остатках",
        description="Безвозвратно удаляет запись об остатках из узла сети.",
        responses={status.HTTP_204_NO_CONTENT: None},
    ),
)
class InventoryViewSet(viewsets.ModelViewSet):
    """ViewSet для управления остатками на складах."""

    queryset = Inventory.objects.select_related("node", "product")
    permission_classes = [IsActiveEmployee]
    filterset_class = InventoryFilter
    serializer_class = InventorySerializer

    def get_queryset(self):  # type: ignore[override]
        qs = super().get_queryset()
        node_ids = get_employee_node_ids(self.request.user)
        if node_ids is not None:
            qs = qs.filter(node_id__in=node_ids)
        return qs

    def partial_update(self, request: Request, *args: object, **kwargs: object) -> Response:
        instance: Inventory = self.get_object()
        old_quantity: int = instance.quantity

        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)

        new_quantity: int = serializer.instance.quantity  # type: ignore[union-attr]
        if new_quantity != old_quantity:
            delta = new_quantity - old_quantity
            note = request.data.get("note", "Корректировка остатка из рабочего пространства")  # type: ignore[union-attr]
            StockMovement.objects.create(
                inventory=serializer.instance,  # type: ignore[misc]
                movement_type=StockMovement.MovementType.ADJUSTMENT,
                quantity=delta,
                note=note,
            )

        return Response(serializer.data)


@extend_schema_view(
    list=extend_schema(
        summary="Список движений товара",
        description=(
            "Возвращает журнал всех движений товара только для чтения (поступления, продажи, корректировки, возвраты). "
            "Используйте этот эндпоинт для аудита изменений остатков за период."
        ),
        responses={status.HTTP_200_OK: StockMovementSerializer(many=True)},
        examples=[
            OpenApiExample(
                "Stock movement list response",
                value=[
                    {
                        "id": 1,
                        "inventory": 1,
                        "movement_type": "IN",
                        "quantity": 50,
                        "note": "Поступление со склада поставщика",
                        "order_item": None,
                        "created_at": "2024-02-10T14:00:00Z",
                    },
                    {
                        "id": 2,
                        "inventory": 1,
                        "movement_type": "OUT",
                        "quantity": -1,
                        "note": "Продажа по заказу #1",
                        "order_item": 1,
                        "created_at": "2024-03-01T10:30:00Z",
                    },
                ],
                response_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        summary="Получить движение товара",
        description="Возвращает подробные данные об отдельной записи движения товара.",
        responses={status.HTTP_200_OK: StockMovementSerializer},
    ),
)
class StockMovementViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet только для чтения движений товара (лог операций)."""

    queryset = StockMovement.objects.select_related("inventory__node", "inventory__product")
    permission_classes = [IsActiveEmployee]
    serializer_class = StockMovementSerializer
