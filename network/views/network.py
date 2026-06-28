"""ViewSet'ы для узлов торговой сети."""

from __future__ import annotations

from typing import Any

from django.db.models import Count
from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.serializers import BaseSerializer

from network.filters import NetworkNodeFilter
from network.models import NetworkNode
from network.permissions import IsActiveEmployee
from network.serializers import NetworkNodeCreateUpdateSerializer, NetworkNodeSerializer


@extend_schema_view(
    list=extend_schema(
        summary="Список узлов сети",
        description=(
            "Возвращает список всех узлов розничной сети "
            "(заводы, розничные сети, индивидуальные предприниматели). "
            "Поддерживает фильтрацию по типу узла, городу, стране и поставщику."
        ),
        responses={status.HTTP_200_OK: NetworkNodeSerializer(many=True)},
        examples=[
            OpenApiExample(
                "Network node list response",
                value=[
                    {
                        "id": 1,
                        "name": "TechFactory LLC",
                        "node_type": "FACTORY",
                        "hierarchy_level": 0,
                        "supplier": None,
                        "supplier_name": None,
                        "debt": "0.00",
                        "email": "factory@techfactory.ru",
                        "country": "Россия",
                        "city": "Москва",
                        "street": "Заводская",
                        "house_number": "1",
                        "products": [],
                        "created_at": "2024-01-01T00:00:00Z",
                    },
                    {
                        "id": 2,
                        "name": "Розничная сеть Северо-Запад",
                        "node_type": "RETAIL_NETWORK",
                        "hierarchy_level": 1,
                        "supplier": 1,
                        "supplier_name": "TechFactory LLC",
                        "debt": "15000.00",
                        "email": "retail@nw.ru",
                        "country": "Россия",
                        "city": "Санкт-Петербург",
                        "street": "Невский проспект",
                        "house_number": "100",
                        "products": [],
                        "created_at": "2024-01-15T00:00:00Z",
                    },
                ],
                response_only=True,
            ),
        ],
    ),
    create=extend_schema(
        summary="Создать узел сети",
        description=(
            "Создаёт новый узел в цепочке поставок. "
            "Допустимые типы узлов: FACTORY, RETAIL_NETWORK, INDIVIDUAL_ENTREPRENEUR. "
            "Заводы (node_type=FACTORY) не могут иметь поставщика. "
            "Все остальные типы узлов требуют указания поставщика."
        ),
        request=NetworkNodeCreateUpdateSerializer,
        responses={status.HTTP_201_CREATED: NetworkNodeCreateUpdateSerializer},
        examples=[
            OpenApiExample(
                "Create retail network node",
                value={
                    "name": "Розничная сеть Урал",
                    "node_type": "RETAIL_NETWORK",
                    "supplier": 1,
                    "email": "ural@retail.ru",
                    "country": "Россия",
                    "city": "Екатеринбург",
                    "street": "Ленина",
                    "house_number": "10",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Create factory node",
                value={
                    "name": "Новый завод",
                    "node_type": "FACTORY",
                    "supplier": None,
                    "email": "plant@factory.ru",
                    "country": "Россия",
                    "city": "Калуга",
                    "street": "Производственная",
                    "house_number": "5",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Create network node response",
                value={
                    "id": 5,
                    "name": "Розничная сеть Урал",
                    "node_type": "RETAIL_NETWORK",
                    "supplier": 1,
                    "email": "ural@retail.ru",
                    "country": "Россия",
                    "city": "Екатеринбург",
                    "street": "Ленина",
                    "house_number": "10",
                    "debt": "0.00",
                },
                response_only=True,
                status_codes=["201"],
            ),
        ],
    ),
    retrieve=extend_schema(
        summary="Получить узел сети",
        description=("Возвращает полные данные одного узла сети, включая имя поставщика и связанные товары."),
        responses={status.HTTP_200_OK: NetworkNodeSerializer},
    ),
    update=extend_schema(
        summary="Обновить узел сети",
        description="Полностью заменяет запись узла сети.",
        request=NetworkNodeCreateUpdateSerializer,
        responses={status.HTTP_200_OK: NetworkNodeCreateUpdateSerializer},
    ),
    partial_update=extend_schema(
        summary="Частично обновить узел сети",
        description="Обновляет одно или несколько полей узла сети без полной замены записи.",
        request=NetworkNodeCreateUpdateSerializer,
        responses={status.HTTP_200_OK: NetworkNodeCreateUpdateSerializer},
        examples=[
            OpenApiExample(
                "Change city only",
                value={"city": "Новосибирск"},
                request_only=True,
            ),
        ],
    ),
    destroy=extend_schema(
        summary="Удалить узел сети",
        description="Безвозвратно удаляет узел сети из цепочки поставок.",
        responses={status.HTTP_204_NO_CONTENT: None},
    ),
)
class NetworkNodeViewSet(viewsets.ModelViewSet):
    """ViewSet для CRUD операций с узлами сети."""

    queryset = (
        NetworkNode.objects.select_related("supplier__supplier__supplier")
        .prefetch_related("products")
        .annotate(clients_count=Count("clients", distinct=True))
    )
    permission_classes = [IsActiveEmployee]
    filterset_class = NetworkNodeFilter

    def get_serializer_class(self) -> type[BaseSerializer[Any]]:
        if self.action in ("create", "update", "partial_update"):
            return NetworkNodeCreateUpdateSerializer
        return NetworkNodeSerializer
