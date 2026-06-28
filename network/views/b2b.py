"""
B2B-эндпоинты: корпоративный доступ для сотрудников.

POST /api/v1/b2b/organizations/{id}/invite/  — пригласить сотрудника по email
GET  /api/v1/b2b/organizations/{id}/members/ — список сотрудников организации
GET  /api/v1/b2b/organizations/{id}/stats/   — статистика использования AI Shop
GET  /api/v1/b2b/me/access/                  — статус корпоративного доступа текущего пользователя
GET  /api/v1/b2b/clients/                    — список B2B-организаций для поставщика
PATCH /api/v1/b2b/clients/{org_id}/set-tier/ — изменение ценового тира организации
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db.models import Avg, Case, Count, IntegerField, Q, Sum, Value, When
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from network.models import Organization, OrganizationInvite, PriceTierChangeLog, UserProfile
from network.permissions import IsActiveEmployee, IsEmployeeOrB2B
from network.services.b2b_pricing import _TIER_DISCOUNTS

User = get_user_model()


class OrgInviteRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(help_text="Email сотрудника для приглашения")


class OrgInviteResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()
    email = serializers.EmailField()
    accepted = serializers.BooleanField()
    member_added = serializers.BooleanField()


class OrgInviteView(APIView):
    """
    Пригласить сотрудника в организацию по email.

    POST /api/v1/b2b/organizations/{org_id}/invite/

    Доступ:
    - is_staff / EMPLOYEE / ADMIN — могут приглашать в любую организацию.
    - B2B-пользователь — может приглашать только в свою организацию (org_id должен совпадать).

    Если пользователь с таким email уже существует — мгновенно привязывается к организации
    (UserProfile.organization) и помечается как B2B, инвайт сразу принимается.
    Если нет — создаётся pending-инвайт (accepted=False), который принимается при регистрации.
    """

    permission_classes = [IsEmployeeOrB2B]

    @extend_schema(
        summary="Пригласить сотрудника в организацию",
        request=OrgInviteRequestSerializer,
        responses={
            status.HTTP_201_CREATED: OrgInviteResponseSerializer,
            status.HTTP_200_OK: OrgInviteResponseSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Ошибка валидации."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Доступ запрещён."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Организация не найдена."),
        },
    )
    def post(self, request: Request, org_id: int) -> Response:
        try:
            org = Organization.objects.get(pk=org_id)
        except Organization.DoesNotExist:
            return Response({"detail": "Организация не найдена."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        if not user.is_staff:
            try:
                profile = user.profile
                if profile.account_type == UserProfile.AccountType.B2B and profile.organization_id != org.pk:
                    return Response(
                        {"detail": "B2B-пользователи могут приглашать только в свою организацию."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
            except AttributeError:
                return Response({"detail": "Нет профиля."}, status=status.HTTP_403_FORBIDDEN)

        req_ser = OrgInviteRequestSerializer(data=request.data)
        req_ser.is_valid(raise_exception=True)
        email: str = req_ser.validated_data["email"]

        invite, created = OrganizationInvite.objects.get_or_create(
            organization=org,
            email=email,
            defaults={"invited_by": request.user},
        )
        if not created and invite.accepted:
            return Response(
                {
                    "detail": "Пользователь уже является членом организации.",
                    "email": email,
                    "accepted": True,
                    "member_added": False,
                },
                status=status.HTTP_200_OK,
            )

        member_added = False
        try:
            target_user = User.objects.get(email=email)
            profile, _ = UserProfile.objects.get_or_create(
                user=target_user,
                defaults={"account_type": UserProfile.AccountType.B2B},
            )
            profile.organization = org
            if profile.account_type == UserProfile.AccountType.CUSTOMER:
                profile.account_type = UserProfile.AccountType.B2B
            profile.save(update_fields=["organization", "account_type"])

            invite.accepted = True
            invite.accepted_at = timezone.now()
            invite.invited_by = invite.invited_by or request.user
            invite.save(update_fields=["accepted", "accepted_at", "invited_by"])
            member_added = True
        except User.DoesNotExist:
            pass

        http_status = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        detail = (
            f"Пользователь {email} добавлен в организацию."
            if member_added
            else f"Приглашение отправлено на {email}. Доступ откроется после регистрации."
        )
        return Response(
            {"detail": detail, "email": email, "accepted": invite.accepted, "member_added": member_added},
            status=http_status,
        )


class OrgB2BMembersView(APIView):
    """
    Список сотрудников организации с их статусом доступа.

    GET /api/v1/b2b/organizations/{org_id}/members/
    Включает pending-приглашения и активных членов.
    """

    permission_classes = [IsEmployeeOrB2B]

    @extend_schema(
        summary="Список членов B2B-организации",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Список членов с ожидающими приглашениями."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Доступ запрещён."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Организация не найдена."),
        },
    )
    def get(self, request: Request, org_id: int) -> Response:
        try:
            org = Organization.objects.get(pk=org_id)
        except Organization.DoesNotExist:
            return Response({"detail": "Организация не найдена."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        if not user.is_staff:
            try:
                profile = user.profile
                if profile.account_type == UserProfile.AccountType.B2B and profile.organization_id != org.pk:
                    return Response({"detail": "Доступ к этой организации запрещён."}, status=status.HTTP_403_FORBIDDEN)
                if profile.account_type not in (
                    UserProfile.AccountType.EMPLOYEE,
                    UserProfile.AccountType.ADMIN,
                    UserProfile.AccountType.B2B,
                ):
                    return Response({"detail": "Доступ запрещён."}, status=status.HTTP_403_FORBIDDEN)
            except AttributeError:
                return Response({"detail": "Нет профиля."}, status=status.HTTP_403_FORBIDDEN)

        active_members = (
            UserProfile.objects.filter(organization=org)
            .select_related("user")
            .order_by("user__last_name", "user__first_name")
        )
        members_data = [
            {
                "id": m.id,
                "username": m.user.username,
                "email": m.user.email,
                "first_name": m.user.first_name,
                "last_name": m.user.last_name,
                "account_type": m.account_type,
                "account_type_display": m.get_account_type_display(),
                "two_factor_enabled": m.two_factor_enabled,
                "joined": m.user.date_joined,
                "status": "active",
            }
            for m in active_members
        ]

        pending_invites = OrganizationInvite.objects.filter(organization=org, accepted=False).order_by("-created_at")
        pending_data = [
            {
                "id": inv.pk,
                "email": inv.email,
                "invited_at": inv.created_at,
                "status": "pending",
            }
            for inv in pending_invites
        ]

        return Response(
            {
                "organization": {
                    "id": org.pk,
                    "name": org.name,
                    "inn": org.inn,
                    "is_active": org.is_active,
                },
                "members_count": active_members.count(),
                "pending_count": pending_invites.count(),
                "members": members_data,
                "pending_invites": pending_data,
            }
        )


class OrgB2BStatsView(APIView):
    """
    Статистика использования AI Shop сотрудниками организации.

    GET /api/v1/b2b/organizations/{org_id}/stats/
    """

    permission_classes = [IsEmployeeOrB2B]

    @extend_schema(
        summary="Статистика использования AI организацией",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Статистика использования AI членами организации."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Доступ запрещён."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Организация не найдена."),
        },
    )
    def get(self, request: Request, org_id: int) -> Response:
        try:
            org = Organization.objects.get(pk=org_id)
        except Organization.DoesNotExist:
            return Response({"detail": "Организация не найдена."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        if not user.is_staff:
            try:
                profile = user.profile
                if profile.account_type == UserProfile.AccountType.B2B and profile.organization_id != org.pk:
                    return Response({"detail": "Доступ к этой организации запрещён."}, status=status.HTTP_403_FORBIDDEN)
                if profile.account_type not in (
                    UserProfile.AccountType.EMPLOYEE,
                    UserProfile.AccountType.ADMIN,
                    UserProfile.AccountType.B2B,
                ):
                    return Response({"detail": "Доступ запрещён."}, status=status.HTTP_403_FORBIDDEN)
            except AttributeError:
                return Response({"detail": "Нет профиля."}, status=status.HTTP_403_FORBIDDEN)

        from ai_assistant.models import AIInteraction

        member_user_ids = list(UserProfile.objects.filter(organization=org).values_list("user_id", flat=True))

        interactions_qs = AIInteraction.objects.filter(user_id__in=member_user_ids)
        agg = interactions_qs.aggregate(
            total_interactions=Count("id"),
            total_tokens_in=Sum("tokens_input"),
            total_tokens_out=Sum("tokens_output"),
            avg_latency_ms=Avg("latency_ms"),
            total_cost_usd=Sum("cost_usd"),
        )

        per_user = (
            interactions_qs.values("user__username", "user__email")
            .annotate(
                interactions=Count("id"),
                tokens_in=Sum("tokens_input"),
                tokens_out=Sum("tokens_output"),
            )
            .order_by("-interactions")[:10]
        )

        return Response(
            {
                "organization": {
                    "id": org.pk,
                    "name": org.name,
                    "is_active": org.is_active,
                },
                "members_count": len(member_user_ids),
                "stats": {
                    "total_interactions": agg["total_interactions"] or 0,
                    "total_tokens_input": agg["total_tokens_in"] or 0,
                    "total_tokens_output": agg["total_tokens_out"] or 0,
                    "avg_latency_ms": round(agg["avg_latency_ms"] or 0),
                    "total_cost_usd": str(agg["total_cost_usd"] or "0.000000"),
                },
                "top_users": list(per_user),
            }
        )


class B2BAccessView(APIView):
    """
    Статус корпоративного доступа текущего пользователя.

    GET /api/v1/b2b/me/access/
    Возвращает информацию об организации и статус корпоративного доступа.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Проверить корпоративный доступ текущего пользователя",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Статус корпоративного доступа."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
        },
    )
    def get(self, request: Request) -> Response:
        try:
            profile = request.user.profile
        except AttributeError:
            return Response(
                {
                    "has_corporate_access": False,
                    "reason": "no_profile",
                    "organization": None,
                }
            )

        org = profile.organization
        if not org:
            return Response(
                {
                    "has_corporate_access": False,
                    "reason": "no_organization",
                    "organization": None,
                }
            )

        has_access = org.is_active and profile.account_type in (
            UserProfile.AccountType.B2B,
            UserProfile.AccountType.EMPLOYEE,
            UserProfile.AccountType.ADMIN,
        )

        return Response(
            {
                "has_corporate_access": has_access,
                "reason": "active" if has_access else "org_inactive",
                "organization": {
                    "id": org.pk,
                    "name": org.name,
                    "inn": org.inn,
                    "is_active": org.is_active,
                },
                "account_type": profile.account_type,
            }
        )


class B2BClientPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class B2BClientListView(APIView):
    """
    Список B2B-организаций для поставщика.

    GET /api/v1/b2b/clients/

    Доступ: только EMPLOYEE и ADMIN.
    B2B-пользователи получают 403.

    Возвращает для каждой организации:
    - id, name, price_tier, price_tier_display, discount_percent, members_count, is_active.

    ADMIN видит все организации. EMPLOYEE видит все организации
    (прямая связь Organisation→NetworkNode в модели отсутствует).

    Поддерживает пагинацию через ?page= и ?page_size= (по умолчанию 20).
    Ответ содержит count, next, previous и results.
    """

    permission_classes = [IsActiveEmployee]

    _VALID_ORDER_FIELDS = {"name", "members_count", "discount_percent"}

    @extend_schema(
        summary="Список B2B клиентских организаций (вид поставщика)",
        parameters=[
            OpenApiParameter("search", str, description="Поиск по названию организации"),
            OpenApiParameter("price_tier", str, description="Фильтр по тиру (RETAIL/BRONZE/SILVER/GOLD)"),
            OpenApiParameter("is_active", str, description="Фильтр по статусу (true/false)"),
            OpenApiParameter(
                "ordering",
                str,
                description="Сортировка: name, -name, members_count, -members_count, discount_percent, -discount_percent",
            ),
            OpenApiParameter("page", int, description="Номер страницы (по умолчанию 1)"),
            OpenApiParameter("page_size", int, description="Размер страницы (по умолчанию 20, максимум 100)"),
        ],
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Пагинированный список B2B-организаций с полями count, next, previous, results."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Только EMPLOYEE/ADMIN."),
        },
    )
    def get(self, request: Request) -> Response:
        search = request.query_params.get("search", "").strip()
        price_tier = request.query_params.get("price_tier", "").strip().upper()
        is_active_param = request.query_params.get("is_active", "").strip().lower()
        ordering_param = request.query_params.get("ordering", "").strip()

        orgs = Organization.objects.annotate(
            members_count=Count(
                "members",
                filter=Q(members__account_type=UserProfile.AccountType.B2B),
            ),
            discount_percent=Case(
                When(price_tier="RETAIL", then=Value(0)),
                When(price_tier="BRONZE", then=Value(5)),
                When(price_tier="SILVER", then=Value(10)),
                When(price_tier="GOLD", then=Value(15)),
                default=Value(0),
                output_field=IntegerField(),
            ),
        )

        if search:
            orgs = orgs.filter(name__icontains=search)
        if price_tier and price_tier in Organization.PriceTier.values:
            orgs = orgs.filter(price_tier=price_tier)
        if is_active_param in ("true", "1"):
            orgs = orgs.filter(is_active=True)
        elif is_active_param in ("false", "0"):
            orgs = orgs.filter(is_active=False)

        order_field = "name"
        descending = False
        if ordering_param:
            raw = ordering_param.lstrip("-")
            if raw in self._VALID_ORDER_FIELDS:
                descending = ordering_param.startswith("-")
                order_field = raw

        db_order = f"-{order_field}" if descending else order_field
        orgs = orgs.order_by(db_order)

        paginator = B2BClientPagination()
        page_qs = paginator.paginate_queryset(orgs, request)

        result = [
            {
                "id": org.pk,
                "name": org.name,
                "inn": org.inn,
                "price_tier": org.price_tier,
                "price_tier_display": org.get_price_tier_display(),
                "discount_percent": org.discount_percent,
                "members_count": org.members_count,
                "is_active": org.is_active,
            }
            for org in (page_qs if page_qs is not None else orgs)
        ]

        return paginator.get_paginated_response(result)


class SetTierRequestSerializer(serializers.Serializer):
    price_tier = serializers.ChoiceField(
        choices=Organization.PriceTier.choices,
        help_text="Новый ценовой уровень: RETAIL / BRONZE / SILVER / GOLD",
    )
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        help_text="Необязательная причина изменения тира (видна B2B-клиенту)",
    )


class B2BClientSetTierView(APIView):
    """
    Изменение ценового тира B2B-организации поставщиком.

    PATCH /api/v1/b2b/clients/{org_id}/set-tier/

    Доступ: только EMPLOYEE и ADMIN. B2B-пользователи получают 403.
    Принимает: { "price_tier": "SILVER" }
    Возвращает обновлённые данные организации.
    """

    permission_classes = [IsActiveEmployee]

    @extend_schema(
        summary="Установить ценовой тир для B2B-организации",
        request=SetTierRequestSerializer,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Организация с обновлённым тиром."),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Недопустимое значение price_tier."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Только EMPLOYEE/ADMIN."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Организация не найдена."),
        },
    )
    def patch(self, request: Request, org_id: int) -> Response:
        try:
            org = Organization.objects.get(pk=org_id)
        except Organization.DoesNotExist:
            return Response({"detail": "Организация не найдена."}, status=status.HTTP_404_NOT_FOUND)

        ser = SetTierRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        new_tier: str = ser.validated_data["price_tier"]
        reason: str = ser.validated_data.get("reason", "")

        old_tier: str = org.price_tier
        org.price_tier = new_tier
        org.save(update_fields=["price_tier"])

        PriceTierChangeLog.objects.create(
            organization=org,
            changed_by=request.user,
            old_tier=old_tier,
            new_tier=new_tier,
            reason=reason,
        )

        if old_tier != new_tier:
            try:
                from network.tasks import send_b2b_tier_change_notifications_task  # noqa: PLC0415

                send_b2b_tier_change_notifications_task.delay(org.pk, old_tier, new_tier)
            except Exception:
                import logging  # noqa: PLC0415

                _log = logging.getLogger(__name__)
                _log.warning(
                    "B2BClientSetTierView: broker недоступен, отправка уведомлений синхронно (org %s)",
                    org.pk,
                )
                from network.services.b2b_tier_notifications import notify_b2b_tier_change  # noqa: PLC0415

                notify_b2b_tier_change(org, old_tier, new_tier)

        discount_pct = int(_TIER_DISCOUNTS.get(new_tier, 0) * 100)
        members_count = UserProfile.objects.filter(
            organization=org,
            account_type=UserProfile.AccountType.B2B,
        ).count()

        return Response(
            {
                "id": org.pk,
                "name": org.name,
                "inn": org.inn,
                "price_tier": org.price_tier,
                "price_tier_display": org.get_price_tier_display(),
                "discount_percent": discount_pct,
                "members_count": members_count,
                "is_active": org.is_active,
            }
        )


class B2BMeTierHistoryView(APIView):
    """
    История изменений ценового тира для текущего B2B-пользователя.

    GET /api/v1/b2b/me/tier-history/

    Доступ: только B2B-пользователи с привязанной организацией.
    Возвращает историю изменений тира своей организации (только чтение).
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="История изменений тира для организации текущего B2B-пользователя",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Список записей изменений тира своей организации."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Только B2B-пользователи с организацией."),
        },
    )
    def get(self, request: Request) -> Response:
        try:
            profile = request.user.profile
        except AttributeError:
            return Response({"detail": "Нет профиля."}, status=status.HTTP_403_FORBIDDEN)

        if profile.account_type != UserProfile.AccountType.B2B:
            return Response(
                {"detail": "Доступ разрешён только B2B-пользователям."},
                status=status.HTTP_403_FORBIDDEN,
            )

        org = profile.organization
        if not org:
            return Response(
                {"detail": "Вы не привязаны к организации."},
                status=status.HTTP_403_FORBIDDEN,
            )

        logs = PriceTierChangeLog.objects.filter(organization=org).select_related("changed_by").order_by("-changed_at")

        data = [
            {
                "id": entry.pk,
                "old_tier": entry.old_tier,
                "old_tier_display": entry.get_old_tier_display(),
                "new_tier": entry.new_tier,
                "new_tier_display": entry.get_new_tier_display(),
                "changed_by": entry.changed_by.username if entry.changed_by else None,
                "changed_at": entry.changed_at,
                "reason": entry.reason or None,
            }
            for entry in logs
        ]

        return Response(
            {
                "organization_id": org.pk,
                "organization_name": org.name,
                "count": len(data),
                "results": data,
            }
        )


class TierHistoryView(APIView):
    """
    История изменений ценового тира B2B-организации.

    GET /api/v1/b2b/clients/{org_id}/tier-history/

    Доступ: только EMPLOYEE и ADMIN. B2B-пользователи получают 403.
    Возвращает список записей в порядке убывания даты (новые сначала).
    """

    permission_classes = [IsActiveEmployee]

    @extend_schema(
        summary="История изменений тира B2B-организации",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Список записей изменений тира."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Только EMPLOYEE/ADMIN."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Организация не найдена."),
        },
    )
    def get(self, request: Request, org_id: int) -> Response:
        try:
            org = Organization.objects.get(pk=org_id)
        except Organization.DoesNotExist:
            return Response({"detail": "Организация не найдена."}, status=status.HTTP_404_NOT_FOUND)

        logs = PriceTierChangeLog.objects.filter(organization=org).select_related("changed_by").order_by("-changed_at")

        data = [
            {
                "id": entry.pk,
                "old_tier": entry.old_tier,
                "old_tier_display": entry.get_old_tier_display(),
                "new_tier": entry.new_tier,
                "new_tier_display": entry.get_new_tier_display(),
                "changed_by": entry.changed_by.username if entry.changed_by else None,
                "changed_at": entry.changed_at,
                "reason": entry.reason or None,
            }
            for entry in logs
        ]

        return Response(
            {
                "organization_id": org.pk,
                "organization_name": org.name,
                "count": len(data),
                "results": data,
            }
        )


class OrgRemoveMemberView(APIView):
    """
    Удалить сотрудника из организации.

    DELETE /api/v1/b2b/organizations/{org_id}/members/{profile_id}/

    Снимает привязку UserProfile.organization и сбрасывает account_type → CUSTOMER.
    Доступ: is_staff / EMPLOYEE / ADMIN — любая организация; B2B — только своя.
    """

    permission_classes = [IsEmployeeOrB2B]

    @extend_schema(
        summary="Удалить сотрудника из B2B-организации",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Сотрудник удалён из организации."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Доступ запрещён."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Организация или профиль не найдены."),
        },
    )
    def delete(self, request: Request, org_id: int, profile_id: int) -> Response:
        try:
            org = Organization.objects.get(pk=org_id)
        except Organization.DoesNotExist:
            return Response({"detail": "Организация не найдена."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        if not user.is_staff:
            try:
                profile = user.profile
                if profile.account_type == UserProfile.AccountType.B2B and profile.organization_id != org.pk:
                    return Response(
                        {"detail": "B2B-пользователи могут управлять только своей организацией."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
            except AttributeError:
                return Response({"detail": "Нет профиля."}, status=status.HTTP_403_FORBIDDEN)

        try:
            target_profile = UserProfile.objects.get(pk=profile_id, organization=org)
        except UserProfile.DoesNotExist:
            return Response({"detail": "Сотрудник не найден в данной организации."}, status=status.HTTP_404_NOT_FOUND)

        email = target_profile.user.email
        target_profile.organization = None
        target_profile.account_type = UserProfile.AccountType.CUSTOMER
        target_profile.save(update_fields=["organization", "account_type"])

        OrganizationInvite.objects.filter(organization=org, email=email).delete()

        return Response({"detail": f"Сотрудник {email} удалён из организации."}, status=status.HTTP_200_OK)


class OrgCancelInviteView(APIView):
    """
    Отменить ожидающее приглашение.

    DELETE /api/v1/b2b/organizations/{org_id}/invites/{invite_id}/

    Удаляет pending-инвайт (accepted=False). Принятые инвайты не затрагиваются.
    Доступ: is_staff / EMPLOYEE / ADMIN — любая организация; B2B — только своя.
    """

    permission_classes = [IsEmployeeOrB2B]

    @extend_schema(
        summary="Отменить ожидающее приглашение в B2B-организацию",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Приглашение отменено."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Доступ запрещён."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Организация или приглашение не найдены."),
        },
    )
    def delete(self, request: Request, org_id: int, invite_id: int) -> Response:
        try:
            org = Organization.objects.get(pk=org_id)
        except Organization.DoesNotExist:
            return Response({"detail": "Организация не найдена."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        if not user.is_staff:
            try:
                profile = user.profile
                if profile.account_type == UserProfile.AccountType.B2B and profile.organization_id != org.pk:
                    return Response(
                        {"detail": "B2B-пользователи могут управлять только своей организацией."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
            except AttributeError:
                return Response({"detail": "Нет профиля."}, status=status.HTTP_403_FORBIDDEN)

        try:
            invite = OrganizationInvite.objects.get(pk=invite_id, organization=org, accepted=False)
        except OrganizationInvite.DoesNotExist:
            return Response(
                {"detail": "Ожидающее приглашение не найдено."},
                status=status.HTTP_404_NOT_FOUND,
            )

        email = invite.email
        invite.delete()

        return Response({"detail": f"Приглашение для {email} отменено."}, status=status.HTTP_200_OK)
