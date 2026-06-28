"""ViewSet'ы для каталога: категории и продукты."""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from network.filters import CategoryFilter, ProductFilter
from network.models import Category, Product
from network.permissions import IsActiveEmployee
from network.serializers import CategorySerializer, ProductSerializer, ProductWriteSerializer


@extend_schema_view(
    list=extend_schema(
        summary="Список категорий",
        description=(
            "Возвращает список всех категорий товаров. Поддерживает фильтрацию по названию и родительской категории."
        ),
        responses={status.HTTP_200_OK: CategorySerializer(many=True)},
        examples=[
            OpenApiExample(
                "Category list response",
                value=[
                    {
                        "id": 1,
                        "name": "Смартфоны",
                        "slug": "smartfony",
                        "description": "Мобильные телефоны",
                        "parent": None,
                        "children_count": 2,
                    },
                    {
                        "id": 2,
                        "name": "Android",
                        "slug": "android",
                        "description": "Смартфоны на Android",
                        "parent": 1,
                        "children_count": 0,
                    },
                ],
                response_only=True,
            ),
        ],
    ),
    create=extend_schema(
        summary="Создать категорию",
        description="Создаёт новую категорию товаров. Опционально может быть вложена в родительскую категорию.",
        request=CategorySerializer,
        responses={status.HTTP_201_CREATED: CategorySerializer},
        examples=[
            OpenApiExample(
                "Create category request",
                value={"name": "Ноутбуки", "description": "Портативные компьютеры", "parent": None},
                request_only=True,
            ),
            OpenApiExample(
                "Create category response",
                value={
                    "id": 5,
                    "name": "Ноутбуки",
                    "slug": "noutbuki",
                    "description": "Портативные компьютеры",
                    "parent": None,
                    "children_count": 0,
                },
                response_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        summary="Получить категорию",
        description="Возвращает данные одной категории, включая количество дочерних категорий.",
        responses={status.HTTP_200_OK: CategorySerializer},
    ),
    update=extend_schema(
        summary="Обновить категорию",
        description="Полностью заменяет запись категории.",
        request=CategorySerializer,
        responses={status.HTTP_200_OK: CategorySerializer},
    ),
    partial_update=extend_schema(
        summary="Частично обновить категорию",
        description="Обновляет одно или несколько полей категории без полной замены записи.",
        request=CategorySerializer,
        responses={status.HTTP_200_OK: CategorySerializer},
    ),
    destroy=extend_schema(
        summary="Удалить категорию",
        description="Безвозвратно удаляет категорию. Категории с дочерними подкатегориями удалить нельзя.",
        responses={status.HTTP_204_NO_CONTENT: None},
    ),
)
class CategoryViewSet(viewsets.ModelViewSet):
    """ViewSet для CRUD операций с категориями товаров."""

    queryset = Category.objects.select_related("parent").prefetch_related("children")
    permission_classes = [IsActiveEmployee]
    filterset_class = CategoryFilter
    serializer_class = CategorySerializer


@extend_schema_view(
    list=extend_schema(
        summary="Список товаров",
        description=(
            "Возвращает список товаров. "
            "Поддерживает фильтрацию по категории, бренду, диапазону цен, узлу сети и наличию на складе."
        ),
        responses={status.HTTP_200_OK: ProductSerializer(many=True)},
        examples=[
            OpenApiExample(
                "Product list response",
                value=[
                    {
                        "id": 1,
                        "name": "iPhone 15 Pro",
                        "model": "A3292",
                        "sku": "APL-IP15P-256",
                        "brand": "Apple",
                        "category": 1,
                        "category_name": "Смартфоны",
                        "description": "Флагманский смартфон Apple",
                        "price": "99990.00",
                        "currency": "RUB",
                        "price_display": "99990.00 ₽",
                        "stock": 15,
                        "image_url": "https://example.com/iphone15pro.jpg",
                        "release_date": "2023-09-22",
                        "network_node": 2,
                    },
                ],
                response_only=True,
            ),
        ],
    ),
    create=extend_schema(
        summary="Создать товар",
        description="Создаёт новый товар. Категория обязательна при создании.",
        request=ProductWriteSerializer,
        responses={status.HTTP_201_CREATED: ProductWriteSerializer},
        examples=[
            OpenApiExample(
                "Create product request",
                value={
                    "name": "Samsung Galaxy S24",
                    "model": "SM-S921B",
                    "sku": "SAM-GS24-128",
                    "brand": "Samsung",
                    "category": 1,
                    "description": "Флагманский смартфон Samsung",
                    "price": "79990.00",
                    "currency": "RUB",
                    "stock": 20,
                    "network_node": 2,
                },
                request_only=True,
            ),
            OpenApiExample(
                "Create product response",
                value={
                    "id": 42,
                    "name": "Samsung Galaxy S24",
                    "model": "SM-S921B",
                    "sku": "SAM-GS24-128",
                    "brand": "Samsung",
                    "category": 1,
                    "description": "Флагманский смартфон Samsung",
                    "price": "79990.00",
                    "currency": "RUB",
                    "stock": 20,
                    "network_node": 2,
                },
                response_only=True,
                status_codes=["201"],
            ),
        ],
    ),
    retrieve=extend_schema(
        summary="Получить товар",
        description="Возвращает полные данные одного товара, включая отформатированную цену и название категории.",
        responses={status.HTTP_200_OK: ProductSerializer},
    ),
    update=extend_schema(
        summary="Обновить товар",
        description=(
            "Полностью заменяет запись товара.\n\n"
            "**Правила доступа:**\n"
            "- ADMIN / is_staff: может обновлять любой товар.\n"
            "- EMPLOYEE: может обновлять только товары своего узла. "
            "EMPLOYEE без привязанного узла получает 403."
        ),
        request=ProductWriteSerializer,
        responses={
            status.HTTP_200_OK: ProductWriteSerializer,
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="EMPLOYEE попытался обновить товар чужого узла."),
        },
    ),
    partial_update=extend_schema(
        summary="Частично обновить товар",
        description=(
            "Обновляет одно или несколько полей товара. Категория необязательна при частичном обновлении.\n\n"
            "**Правила доступа:**\n"
            "- ADMIN / is_staff: может обновлять любое поле любого товара.\n"
            "- EMPLOYEE: может обновлять любые поля, но только товары своего узла. "
            "EMPLOYEE без привязанного узла получает 403."
        ),
        request=ProductWriteSerializer,
        responses={
            status.HTTP_200_OK: ProductWriteSerializer,
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="EMPLOYEE попытался обновить товар чужого узла."),
        },
        examples=[
            OpenApiExample(
                "Update stock only",
                value={"stock": 50},
                request_only=True,
            ),
            OpenApiExample(
                "Save AI description",
                value={"description": "Профессиональный смартфон с продвинутой камерой..."},
                request_only=True,
            ),
        ],
    ),
    destroy=extend_schema(
        summary="Удалить товар",
        description="Безвозвратно удаляет товар из каталога.",
        responses={status.HTTP_204_NO_CONTENT: None},
    ),
)
class ProductViewSet(viewsets.ModelViewSet):
    """
    ViewSet для CRUD операций с продуктами.

    Права доступа на update (PUT) и partial_update (PATCH):
    - ADMIN / is_staff: любые поля, любой товар.
    - EMPLOYEE: любые поля, но только товары своего узла сети
      (object-level ownership: product.network_node_id == profile.node_id).
      EMPLOYEE без привязанного узла → 403 немедленно.
      Попытка обновить чужой товар → 403.

    Все остальные действия (list/retrieve/create/destroy): только IsActiveEmployee.
    """

    queryset = Product.objects.select_related("network_node", "category")
    permission_classes = [IsActiveEmployee]
    filterset_class = ProductFilter

    def get_serializer_class(self) -> type[BaseSerializer[Any]]:
        if self.action in ("create", "update", "partial_update"):
            return ProductWriteSerializer
        return ProductSerializer

    def _check_node_ownership(self, request: Request) -> Response | None:
        """
        Enforce node-level ownership for EMPLOYEE users.

        Returns a 403 Response if the caller is an EMPLOYEE who either has no
        node assigned or whose node does not match the product's network_node.
        Returns None if the caller is an ADMIN/is_staff (no restriction).

        Must be called after self.get_object() to ensure the product exists.
        """
        user = request.user
        is_admin = user.is_staff
        try:
            profile = user.profile
            account_type: str = profile.account_type
            if account_type == "ADMIN":
                is_admin = True
        except AttributeError:
            account_type = ""

        if is_admin:
            return None

        if account_type == "EMPLOYEE":
            product = self.get_object()
            node_id = getattr(profile, "node_id", None)
            if not node_id or product.network_node_id != node_id:
                return Response(
                    {"detail": "Сотрудники могут редактировать только товары своего узла сети."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        return None

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        PUT для продукта с проверкой владения на уровне объекта.

        ADMIN / is_staff: полный доступ к любому товару.
        EMPLOYEE: только товары своего узла; без узла → 403.
        """
        denial = self._check_node_ownership(request)
        if denial is not None:
            return denial
        return super().update(request, *args, **kwargs)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        PATCH для продукта с проверкой владения на уровне объекта.

        ADMIN / is_staff: полный доступ к любому товару.
        EMPLOYEE: только товары своего узла; без узла → 403.
        """
        denial = self._check_node_ownership(request)
        if denial is not None:
            return denial
        kwargs["partial"] = True
        return self.update(request, *args, **kwargs)
