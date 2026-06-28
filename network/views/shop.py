"""
AI Shop — публичные shopper-эндпоинты.

Все доступны любому залогиненному пользователю (CUSTOMER, B2B, EMPLOYEE):
- GET  /api/v1/shop/categories/            — список категорий
- GET  /api/v1/shop/products/              — каталог товаров (фильтр + поиск + пагинация)
- GET  /api/v1/shop/products/<id>/         — карточка товара
- POST /api/v1/shop/checkout/              — оформить заказ из корзины
- GET  /api/v1/shop/orders/                — мои заказы
- POST /api/v1/shop/orders/<id>/pay/       — оплатить заказ (СБП тестовый режим)

Не путать с административными `/api/v1/products/`, `/api/v1/orders/` —
те остаются под IsActiveEmployee и не доступны покупателям.
"""

from __future__ import annotations

import logging
import uuid

from django.db import transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from network.models import Category, Order, Product
from network.serializers.catalog import CategorySerializer, ProductSerializer
from network.serializers.shop import (
    CheckoutOrderSerializer,
    CheckoutRequestSerializer,
    build_orders_from_cart,
)

_logger = logging.getLogger(__name__)


class ShopProductPagination(PageNumberPagination):
    """Пагинация витрины: 24 товара на страницу, максимум 100."""

    page_size = 24
    page_size_query_param = "page_size"
    max_page_size = 100


class ShopCategoryListView(APIView):
    """GET /api/v1/shop/categories/ — публичный список категорий для витрины."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Список категорий магазина",
        description="Возвращает все категории товаров для витрины магазина.",
        responses={status.HTTP_200_OK: CategorySerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        qs = Category.objects.select_related("parent").prefetch_related("children").order_by("name")
        return Response(CategorySerializer(qs, many=True).data)


class ShopProductListView(APIView):
    """
    GET /api/v1/shop/products/ — каталог товаров для витрины.

    Query params:
        category — id категории (int)
        search   — текстовый поиск по name/brand (icontains)
        in_stock — '1' / 'true', чтобы оставить только товары в наличии
        page, page_size — пагинация
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Список товаров магазина",
        description=(
            "Возвращает постраничный каталог товаров. "
            "Поддерживает фильтр по категории (id), текстовый поиск по наименованию/бренду и флаг in_stock."
        ),
        responses={status.HTTP_200_OK: ProductSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        qs = Product.objects.select_related("network_node", "category").order_by("name")

        category_id = request.query_params.get("category")
        if category_id:
            try:
                qs = qs.filter(category_id=int(category_id))
            except ValueError:
                return Response(
                    {"detail": "Параметр 'category' должен быть целым числом."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(brand__icontains=search))

        in_stock = (request.query_params.get("in_stock") or "").lower()
        if in_stock in ("1", "true", "yes"):
            qs = qs.filter(stock__gt=0)

        paginator = ShopProductPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        serializer = ProductSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class ShopProductDetailView(APIView):
    """GET /api/v1/shop/products/<id>/ — карточка товара."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Карточка товара магазина",
        description="Возвращает полную карточку товара для витрины.",
        responses={
            status.HTTP_200_OK: ProductSerializer,
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Товар не найден."),
        },
    )
    def get(self, request: Request, pk: int) -> Response:
        try:
            product = Product.objects.select_related("network_node", "category").get(pk=pk)
        except Product.DoesNotExist:
            return Response({"detail": "Товар не найден."}, status=status.HTTP_404_NOT_FOUND)
        return Response(ProductSerializer(product).data)


class ShopCheckoutView(APIView):
    """
    POST /api/v1/shop/checkout/ — оформление заказа из корзины.

    Тело запроса:
        {
            "items": [{"product_id": 1, "quantity": 2}, ...],
            "note": "Доставить после 18:00"
        }

    Возвращает 201 + список созданных заказов (по одному на каждого продавца).
    Если все товары от одного продавца — список из одного заказа.
    Если товары от разных продавцов — список из нескольких заказов, по одному
    на каждый seller_node в порядке первого появления в корзине.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Оформить заказ из корзины",
        description=(
            "Создаёт один или несколько Order (по одному на каждого продавца) "
            "с позициями (OrderItem) в единой транзакции. "
            "buyer = request.user, seller_node = узел каждого товара, status = PENDING. "
            "total_amount пересчитывается на сервере по текущей цене Product.price. "
            "Возвращает список заказов."
        ),
        request=CheckoutRequestSerializer,
        responses={
            status.HTTP_201_CREATED: CheckoutOrderSerializer(many=True),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Некорректные данные корзины."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
        },
        examples=[
            OpenApiExample(
                "Checkout request",
                value={
                    "items": [
                        {"product_id": 1, "quantity": 1},
                        {"product_id": 4, "quantity": 2},
                    ],
                    "note": "Самовывоз из ТЦ Метрополис",
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        req_serializer = CheckoutRequestSerializer(data=request.data)
        req_serializer.is_valid(raise_exception=True)
        items = req_serializer.validated_data["items"]
        note = req_serializer.validated_data.get("note", "")

        with transaction.atomic():
            orders = build_orders_from_cart(buyer=request.user, items=items, note=note)
            order_pks = [o.pk for o in orders]
            # Reload with related objects, preserving original seller-appearance order
            orders_by_pk = {
                o.pk: o
                for o in Order.objects.select_related("seller_node", "buyer")
                .prefetch_related("items__product")
                .filter(pk__in=order_pks)
            }
            orders = [orders_by_pk[pk] for pk in order_pks]

        return Response(CheckoutOrderSerializer(orders, many=True).data, status=status.HTTP_201_CREATED)


class ShopMyOrdersView(APIView):
    """
    GET /api/v1/shop/orders/ — список заказов текущего покупателя.

    Возвращает Order'ы, где buyer == request.user, сортировка от новых к старым.
    Включает items для отображения состава заказа.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Мои заказы в магазине",
        description="Возвращает заказы текущего пользователя в магазине, сортировка от новых к старым.",
        responses={status.HTTP_200_OK: CheckoutOrderSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        qs = (
            Order.objects.filter(buyer=request.user)
            .select_related("seller_node", "buyer")
            .prefetch_related("items__product")
            .order_by("-created_at")
        )
        return Response(CheckoutOrderSerializer(qs, many=True).data)


class ShopPayOrderView(APIView):
    """
    POST /api/v1/shop/orders/<pk>/pay/

    Оплачивает заказ покупателя через СБП в тестовом режиме.

    Допустимые условия:
    - Заказ принадлежит request.user (buyer == request.user).
    - Статус заказа == PENDING.

    Действия:
    1. Инициирует PaymentAttempt через провайдер СБП (mock).
    2. Сразу подтверждает платёж (тестовый режим — один шаг).
    3. Переводит заказ в статус CONFIRMED.
    4. Возвращает обновлённые данные заказа.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Оплатить заказ (СБП тестовый режим)",
        description=(
            "Инициирует и подтверждает тестовый СБП-платёж за заказ в один шаг. "
            "Заказ должен принадлежать текущему пользователю и находиться в статусе PENDING. "
            "После успешной оплаты статус заказа меняется на CONFIRMED."
        ),
        request=None,
        responses={
            status.HTTP_200_OK: CheckoutOrderSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Заказ уже оплачен или имеет неверный статус."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Заказ не найден."),
        },
    )
    def post(self, request: Request, pk: int) -> Response:
        try:
            order = (
                Order.objects.select_related("seller_node", "buyer")
                .prefetch_related("items__product")
                .get(pk=pk, buyer=request.user)
            )
        except Order.DoesNotExist:
            return Response({"detail": "Заказ не найден."}, status=status.HTTP_404_NOT_FOUND)

        if order.status != Order.Status.PENDING:
            return Response(
                {"detail": f"Невозможно оплатить заказ со статусом '{order.get_status_display()}'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from payments.models import PaymentAttempt  # noqa: PLC0415
        from payments.providers import get_payment_provider  # noqa: PLC0415

        provider = get_payment_provider()
        result = provider.init_payment(
            amount=float(order.total_amount),
            currency=order.currency,
            order_id=order.pk,
            description=f"Оплата заказа #{order.pk}",
        )

        attempt_uuid = uuid.UUID(result.attempt_id)
        PaymentAttempt.objects.create(
            attempt_id=attempt_uuid,
            user=request.user,
            order_id=order.pk,
            provider=result.provider,
            status=PaymentAttempt.Status.COMPLETED,
            amount=order.total_amount,
            currency=order.currency,
            test_mode=result.test_mode,
            qr_url=result.qr_url,
        )

        with transaction.atomic():
            updated = Order.objects.select_for_update().get(pk=order.pk, status=Order.Status.PENDING)
            updated.status = Order.Status.CONFIRMED
            updated.save(update_fields=["status"])

        order.refresh_from_db()
        _logger.info("Order #%s paid (test SBP) and confirmed by user %s", order.pk, request.user.pk)
        return Response(CheckoutOrderSerializer(order).data)
