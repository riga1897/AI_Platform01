"""Эндпоинт для просмотра сотрудников организации."""

from __future__ import annotations

from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from network.models import Organization, UserProfile
from network.permissions import IsEmployeeOrB2B


class OrgMemberSerializer(serializers.ModelSerializer):
    """Сериализатор сотрудника организации."""

    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    account_type_display = serializers.CharField(source="get_account_type_display", read_only=True)
    joined = serializers.DateTimeField(source="user.date_joined", read_only=True)

    class Meta:
        model = UserProfile
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "account_type",
            "account_type_display",
            "two_factor_enabled",
            "joined",
        ]


_ORG_INFO_SERIALIZER = inline_serializer(
    name="OrgMembersResponse",
    fields={
        "organization": inline_serializer(
            name="OrgInfo",
            fields={
                "id": serializers.IntegerField(),
                "name": serializers.CharField(),
                "inn": serializers.CharField(),
            },
        ),
        "members_count": serializers.IntegerField(),
        "members": OrgMemberSerializer(many=True),
    },
)


class OrgMembersView(APIView):
    """
    Список сотрудников (членов) организации.

    GET /api/v1/organizations/{org_id}/members/
    Доступно: сотрудники/администраторы (все организации) и B2B (только своя).
    """

    permission_classes = [IsEmployeeOrB2B]

    @extend_schema(
        summary="Список сотрудников организации",
        description=(
            "Возвращает сотрудников с доступом к AI Shop для указанной организации. "
            "Сотрудники и администраторы видят любую организацию; B2B-пользователи — только свою."
        ),
        responses={
            status.HTTP_200_OK: _ORG_INFO_SERIALIZER,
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
                if profile.account_type == "B2B" and profile.organization_id != org.pk:
                    return Response(
                        {"detail": "Доступ к этой организации запрещён."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
                if profile.account_type not in ("EMPLOYEE", "ADMIN", "B2B"):
                    return Response(
                        {"detail": "Доступ запрещён."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
            except AttributeError:
                return Response({"detail": "Нет профиля."}, status=status.HTTP_403_FORBIDDEN)

        members = (
            UserProfile.objects.filter(organization=org)
            .select_related("user")
            .order_by("user__last_name", "user__first_name")
        )
        serializer = OrgMemberSerializer(members, many=True)
        return Response(
            {
                "organization": {"id": org.pk, "name": org.name, "inn": org.inn},
                "members_count": members.count(),
                "members": serializer.data,
            }
        )
