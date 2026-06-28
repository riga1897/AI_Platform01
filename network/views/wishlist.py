"""Представления для вишлиста пользователя."""

from __future__ import annotations

from django.db.models import Case, IntegerField, Value, When
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from network.models import Wishlist, WishlistItem
from network.serializers.wishlist import WishlistItemSerializer, WishlistSerializer

_PRIORITY_ORDER = Case(
    When(priority="HIGH", then=Value(0)),
    When(priority="MEDIUM", then=Value(1)),
    When(priority="LOW", then=Value(2)),
    default=Value(3),
    output_field=IntegerField(),
)


class WishlistView(APIView):
    """
    Получить или создать вишлист текущего пользователя.

    GET /api/v1/wishlist/ — вернуть вишлист со всеми позициями.
    Вишлист создаётся автоматически при первом обращении.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Мой вишлист",
        description="Возвращает вишлист текущего пользователя со всеми позициями. При отсутствии создаётся автоматически.",
        responses={status.HTTP_200_OK: WishlistSerializer},
    )
    def get(self, request: Request) -> Response:
        wishlist, _ = Wishlist.objects.get_or_create(user=request.user)
        serializer = WishlistSerializer(wishlist, context={"request": request})
        return Response(serializer.data)

    @extend_schema(
        summary="Обновить настройки вишлиста",
        description=(
            "Управление настройками вишлиста — в частности, согласием "
            "consent_aggregate_demand на участие в обезличенной сетевой "
            "аналитике спроса. Опт-аут немедленно исключает позиции "
            "пользователя из агрегатов."
        ),
        request=WishlistSerializer,
        responses={status.HTTP_200_OK: WishlistSerializer},
    )
    def patch(self, request: Request) -> Response:
        wishlist, _ = Wishlist.objects.get_or_create(user=request.user)
        serializer = WishlistSerializer(wishlist, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class WishlistItemViewSet(ModelViewSet):
    """
    CRUD для позиций вишлиста текущего пользователя.

    POST   /api/v1/wishlist/items/        — добавить товар
    GET    /api/v1/wishlist/items/{id}/   — получить товар
    PATCH  /api/v1/wishlist/items/{id}/   — обновить товар
    DELETE /api/v1/wishlist/items/{id}/   — удалить товар
    """

    permission_classes = [IsAuthenticated]
    serializer_class = WishlistItemSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return WishlistItem.objects.none()
        wishlist, _ = Wishlist.objects.get_or_create(user=self.request.user)
        return (
            WishlistItem.objects.filter(wishlist=wishlist)
            .annotate(priority_rank=_PRIORITY_ORDER)
            .order_by("priority_rank", "name")
        )

    @extend_schema(
        summary="Список позиций вишлиста",
        description="Возвращает все позиции вишлиста текущего пользователя.",
        responses={status.HTTP_200_OK: WishlistItemSerializer(many=True)},
    )
    def list(self, request: Request, *args, **kwargs) -> Response:
        return super().list(request, *args, **kwargs)

    @extend_schema(
        summary="Добавить позицию в вишлист",
        description="Добавляет новую позицию в вишлист текущего пользователя.",
        request=WishlistItemSerializer,
        responses={status.HTTP_201_CREATED: WishlistItemSerializer},
    )
    def create(self, request: Request, *args, **kwargs) -> Response:
        return super().create(request, *args, **kwargs)

    @extend_schema(
        summary="Обновить позицию вишлиста",
        description="Частично обновляет позицию вишлиста (название, цена, приоритет, статус, заметки).",
        request=WishlistItemSerializer,
        responses={status.HTTP_200_OK: WishlistItemSerializer},
    )
    def partial_update(self, request: Request, *args, **kwargs) -> Response:
        return super().partial_update(request, *args, **kwargs)

    @extend_schema(
        summary="Удалить позицию вишлиста",
        description="Удаляет позицию из вишлиста.",
        responses={status.HTTP_204_NO_CONTENT: OpenApiResponse(description="Удалено.")},
    )
    def destroy(self, request: Request, *args, **kwargs) -> Response:
        return super().destroy(request, *args, **kwargs)

    def perform_create(self, serializer: WishlistItemSerializer) -> None:
        wishlist, _ = Wishlist.objects.get_or_create(user=self.request.user)
        url = serializer.validated_data.get("url", "")
        enrichment: dict = {}
        if url:
            try:
                from network.services.wishlist_enrich import enrich_from_marketplace_url

                enrichment = enrich_from_marketplace_url(url)
            except Exception:
                pass
        save_kwargs: dict = {"wishlist": wishlist}
        user_name = serializer.validated_data.get("name", "")
        if not user_name:
            if enrichment.get("name"):
                save_kwargs["name"] = enrichment["name"]
            elif url:
                from urllib.parse import urlparse  # noqa: PLC0415

                domain = urlparse(url).netloc or url
                save_kwargs["name"] = f"Товар с {domain}"
            else:
                save_kwargs["name"] = "Товар из вишлиста"
        if enrichment.get("price") is not None and serializer.validated_data.get("price", 0) == 0:
            save_kwargs["price"] = enrichment["price"]
        serializer.save(**save_kwargs)
