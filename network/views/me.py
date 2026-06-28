"""
Self-service кабинет пользователя (эндпоинты /api/v1/me/).

Все эндпоинты доступны только аутентифицированному пользователю.
Данные строго фильтруются по request.user — чужие данные недоступны.

Эндпоинты:
- GET  /api/v1/me/          — профиль текущего пользователя
- PATCH /api/v1/me/         — обновление (phone, first_name, last_name)
- GET  /api/v1/me/orders/   — заказы текущего пользователя
- GET  /api/v1/me/returns/  — возвраты текущего пользователя
- POST /api/v1/me/consent/  — принятие согласия (152-ФЗ)
- DELETE /api/v1/me/        — запрос на удаление данных
"""

from __future__ import annotations

from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from network.models import LoginAudit, Order, ReturnRequest, UserProfile
from network.permissions import Requires2FA


class UserProfileMeSerializer(serializers.ModelSerializer):
    """Сериализатор профиля для self-service кабинета."""

    email = serializers.EmailField(source="user.email", read_only=True)
    first_name = serializers.CharField(source="user.first_name", required=False)
    last_name = serializers.CharField(source="user.last_name", required=False)
    username = serializers.CharField(source="user.username", read_only=True)
    node_name = serializers.SerializerMethodField()
    node_type = serializers.SerializerMethodField()
    node_hierarchy_level = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = [
            "username",
            "email",
            "first_name",
            "last_name",
            "phone",
            "account_type",
            "two_factor_enabled",
            "loyalty_points",
            "consent_date",
            "data_deletion_requested",
            "organization",
            "notify_wishlist_available",
            "notify_wishlist_price_drop",
            "node",
            "node_name",
            "node_type",
            "node_hierarchy_level",
        ]
        read_only_fields = [
            "account_type",
            "two_factor_enabled",
            "loyalty_points",
            "consent_date",
            "data_deletion_requested",
            "organization",
            "node",
            "node_name",
            "node_type",
            "node_hierarchy_level",
        ]

    def get_node_name(self, obj: UserProfile) -> str | None:
        return obj.node.name if obj.node else None

    def get_node_type(self, obj: UserProfile) -> str | None:
        return obj.node.node_type if obj.node else None

    def get_node_hierarchy_level(self, obj: UserProfile) -> int | None:
        return obj.node.hierarchy_level if obj.node else None

    def update(self, instance: UserProfile, validated_data: dict) -> UserProfile:
        user_data = validated_data.pop("user", {})
        user = instance.user
        for attr, value in user_data.items():
            setattr(user, attr, value)
        user.save(update_fields=list(user_data.keys()) if user_data else [])
        return super().update(instance, validated_data)  # type: ignore[no-any-return]


class OrderMiniSerializer(serializers.ModelSerializer):
    """Краткий сериализатор заказа для кабинета."""

    class Meta:
        model = Order
        fields = ["id", "status", "total_amount", "currency", "created_at"]


class ReturnRequestMiniSerializer(serializers.ModelSerializer):
    """Краткий сериализатор заявки на возврат для кабинета."""

    class Meta:
        model = ReturnRequest
        fields = ["id", "reason", "status", "created_at"]


class MeView(APIView):
    """
    GET/PATCH/DELETE /api/v1/me/

    GET    — профиль текущего пользователя.
    PATCH  — обновление phone, first_name, last_name.
    DELETE — выставляет флаг data_deletion_requested=True.

    Requires2FA: B2B/EMPLOYEE без активированной 2FA получают 403.
    Если UserProfile отсутствует — создаётся автоматически (get_or_create).
    """

    permission_classes = [IsAuthenticated, Requires2FA]

    def _get_or_create_profile(self, request: Request) -> UserProfile:
        """Возвращает UserProfile текущего пользователя, создавая его при необходимости."""
        account_type = (
            UserProfile.AccountType.ADMIN
            if request.user.is_staff  # type: ignore[union-attr]
            else UserProfile.AccountType.CUSTOMER
        )
        profile, _ = UserProfile.objects.get_or_create(
            user=request.user,  # type: ignore[misc]
            defaults={"account_type": account_type},
        )
        return profile

    @extend_schema(
        summary="Мой профиль",
        description="Возвращает профиль текущего аутентифицированного пользователя.",
        responses={status.HTTP_200_OK: UserProfileMeSerializer},
    )
    def get(self, request: Request) -> Response:
        profile = self._get_or_create_profile(request)
        serializer = UserProfileMeSerializer(profile)
        return Response(serializer.data)

    @extend_schema(
        summary="Обновить мой профиль",
        description="Частично обновляет профиль аутентифицированного пользователя (телефон, имя, фамилия).",
        request=UserProfileMeSerializer,
        responses={status.HTTP_200_OK: UserProfileMeSerializer},
    )
    def patch(self, request: Request) -> Response:
        profile = self._get_or_create_profile(request)
        serializer = UserProfileMeSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @extend_schema(
        summary="Запросить удаление аккаунта",
        description=(
            "Помечает аккаунт для удаления (GDPR / 152-ФЗ). Персональные данные будут удалены в течение 30 дней."
        ),
        request=None,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Запрос на удаление принят."),
        },
    )
    def delete(self, request: Request) -> Response:
        profile = self._get_or_create_profile(request)
        profile.data_deletion_requested = True
        profile.save(update_fields=["data_deletion_requested"])
        return Response(
            {"detail": "Запрос на удаление данных принят. Ваши данные будут удалены в течение 30 дней."},
            status=status.HTTP_200_OK,
        )


class MeOrdersView(APIView):
    """GET /api/v1/me/orders/ — заказы текущего пользователя. Requires2FA guard.

    Безопасен при отсутствии UserProfile: запрос идёт напрямую через buyer=request.user,
    профиль не разыменовывается. get_or_create не требуется.
    """

    permission_classes = [IsAuthenticated, Requires2FA]

    @extend_schema(
        summary="Мои заказы",
        description="Возвращает список всех заказов текущего аутентифицированного пользователя.",
        responses={status.HTTP_200_OK: OrderMiniSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        orders = Order.objects.filter(buyer=request.user).order_by("-created_at")  # type: ignore[misc]
        serializer = OrderMiniSerializer(orders, many=True)
        return Response(serializer.data)


class MeReturnsView(APIView):
    """GET /api/v1/me/returns/ — возвраты текущего пользователя. Requires2FA guard.

    Безопасен при отсутствии UserProfile: запрос идёт напрямую через buyer=request.user,
    профиль не разыменовывается. get_or_create не требуется.
    """

    permission_classes = [IsAuthenticated, Requires2FA]

    @extend_schema(
        summary="Мои заявки на возврат",
        description="Возвращает список всех заявок на возврат текущего аутентифицированного пользователя.",
        responses={status.HTTP_200_OK: ReturnRequestMiniSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        returns = ReturnRequest.objects.filter(buyer=request.user).order_by("-created_at")  # type: ignore[misc]
        serializer = ReturnRequestMiniSerializer(returns, many=True)
        return Response(serializer.data)


class MeConsentView(APIView):
    """POST /api/v1/me/consent/ — принять согласие на обработку данных (152-ФЗ). Requires2FA guard."""

    permission_classes = [IsAuthenticated, Requires2FA]

    @extend_schema(
        summary="Принять согласие на обработку данных",
        description=(
            "Фиксирует согласие пользователя на обработку персональных данных согласно 152-ФЗ. "
            "Сохраняет текущую метку времени как consent_date в профиле пользователя."
        ),
        request=None,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Согласие успешно зафиксировано."),
        },
    )
    def post(self, request: Request) -> Response:
        profile, _ = UserProfile.objects.get_or_create(user=request.user)  # type: ignore[union-attr]
        profile.consent_date = timezone.now()
        profile.save(update_fields=["consent_date"])
        return Response(
            {"detail": "Согласие принято.", "consent_date": profile.consent_date},
            status=status.HTTP_200_OK,
        )


class LoginAuditSerializer(serializers.ModelSerializer):
    """Сериализатор записи аудита входа для кабинета пользователя."""

    class Meta:
        model = LoginAudit
        fields = ["id", "ip_address", "user_agent", "timestamp", "success", "failure_reason"]
        read_only_fields = fields


class LoginHistoryPagination(PageNumberPagination):
    """Пагинация для истории входов: 20 записей на страницу, максимум 100."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class MeLoginHistoryView(APIView):
    """
    GET /api/v1/me/login-history/

    Возвращает записи аудита входов текущего пользователя с пагинацией.
    Записи отсортированы от новейшей к старейшей.

    Query params:
        page      — номер страницы (по умолчанию 1)
        page_size — записей на страницу (по умолчанию 20, максимум 100)

    Безопасен при отсутствии UserProfile: запрос идёт напрямую через user=request.user,
    профиль не разыменовывается. get_or_create не требуется.
    """

    permission_classes = [IsAuthenticated, Requires2FA]

    @extend_schema(
        summary="История входов в аккаунт",
        description=(
            "Возвращает постраничный журнал всех попыток входа текущего пользователя, "
            "отсортированный от новых к старым. Включает IP-адрес, User-Agent, метку времени и результат."
        ),
        responses={status.HTTP_200_OK: LoginAuditSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        qs = LoginAudit.objects.filter(user=request.user).order_by("-timestamp")  # type: ignore[misc]
        paginator = LoginHistoryPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        serializer = LoginAuditSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)
