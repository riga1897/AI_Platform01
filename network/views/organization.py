"""ViewSet для B2B-организаций."""

from __future__ import annotations

from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import serializers, status, viewsets

from network.models import Organization
from network.permissions import IsActiveEmployee, IsEmployeeOrB2B


class OrganizationSerializer(serializers.ModelSerializer):
    """Сериализатор для модели Organization."""

    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "inn",
            "kpp",
            "legal_address",
            "contact_person",
            "contact_email",
            "contact_phone",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


@extend_schema_view(
    list=extend_schema(
        summary="Список организаций",
        description=(
            "Возвращает список B2B-организаций. "
            "Сотрудники и администраторы видят все организации; B2B-пользователи — только свою."
        ),
        responses={status.HTTP_200_OK: OrganizationSerializer(many=True)},
        examples=[
            OpenApiExample(
                "Organization list response",
                value=[
                    {
                        "id": 1,
                        "name": 'ООО "ТехноТрейд"',
                        "inn": "7701234567",
                        "kpp": "770101001",
                        "legal_address": "г. Москва, ул. Тверская, д. 10, офис 5",
                        "contact_person": "Иванов Иван Иванович",
                        "contact_email": "ivanov@technotrade.ru",
                        "contact_phone": "+7 (495) 123-45-67",
                        "created_at": "2024-01-10T09:00:00Z",
                        "updated_at": "2024-01-10T09:00:00Z",
                    },
                ],
                response_only=True,
            ),
        ],
    ),
    create=extend_schema(
        summary="Создать организацию",
        description="Создаёт новую B2B-организацию. Требует доступа сотрудника или администратора.",
        request=OrganizationSerializer,
        responses={status.HTTP_201_CREATED: OrganizationSerializer},
        examples=[
            OpenApiExample(
                "Create organization request",
                value={
                    "name": 'ООО "СтройМатериалы Сибирь"',
                    "inn": "5407123456",
                    "kpp": "540701001",
                    "legal_address": "г. Новосибирск, ул. Красный проспект, д. 25",
                    "contact_person": "Петров Алексей Сергеевич",
                    "contact_email": "petrov@stroy-sibir.ru",
                    "contact_phone": "+7 (383) 222-33-44",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Create organization response",
                value={
                    "id": 8,
                    "name": 'ООО "СтройМатериалы Сибирь"',
                    "inn": "5407123456",
                    "kpp": "540701001",
                    "legal_address": "г. Новосибирск, ул. Красный проспект, д. 25",
                    "contact_person": "Петров Алексей Сергеевич",
                    "contact_email": "petrov@stroy-sibir.ru",
                    "contact_phone": "+7 (383) 222-33-44",
                    "created_at": "2026-05-06T12:00:00Z",
                    "updated_at": "2026-05-06T12:00:00Z",
                },
                response_only=True,
                status_codes=["201"],
            ),
        ],
    ),
    retrieve=extend_schema(
        summary="Получить организацию",
        description=(
            "Возвращает данные одной B2B-организации. B2B-пользователи могут получать только свою организацию."
        ),
        responses={status.HTTP_200_OK: OrganizationSerializer},
    ),
    update=extend_schema(
        summary="Обновить организацию",
        description="Полностью заменяет запись организации. Требует доступа сотрудника или администратора.",
        request=OrganizationSerializer,
        responses={status.HTTP_200_OK: OrganizationSerializer},
        examples=[
            OpenApiExample(
                "Update organization request",
                value={
                    "name": 'ООО "ТехноТрейд Плюс"',
                    "inn": "7701234567",
                    "kpp": "770101001",
                    "legal_address": "г. Москва, ул. Тверская, д. 15, офис 3",
                    "contact_person": "Сидоров Пётр Николаевич",
                    "contact_email": "sidorov@technotrade-plus.ru",
                    "contact_phone": "+7 (495) 987-65-43",
                },
                request_only=True,
            ),
        ],
    ),
    partial_update=extend_schema(
        summary="Частично обновить организацию",
        description=(
            "Обновляет одно или несколько полей организации без полной замены записи. "
            "Требует доступа сотрудника или администратора."
        ),
        request=OrganizationSerializer,
        responses={status.HTTP_200_OK: OrganizationSerializer},
        examples=[
            OpenApiExample(
                "Update contact person only",
                value={"contact_person": "Козлов Дмитрий Александрович", "contact_phone": "+7 (495) 000-11-22"},
                request_only=True,
            ),
            OpenApiExample(
                "Update legal address",
                value={"legal_address": "г. Москва, ул. Арбат, д. 1, офис 100"},
                request_only=True,
            ),
        ],
    ),
    destroy=extend_schema(
        summary="Удалить организацию",
        description="Безвозвратно удаляет B2B-организацию. Требует доступа сотрудника или администратора.",
        responses={status.HTTP_204_NO_CONTENT: None},
    ),
)
class OrganizationViewSet(viewsets.ModelViewSet):
    """
    ViewSet для CRUD операций с организациями.

    Доступ:
    - Сотрудники (EMPLOYEE/ADMIN/is_staff): полный CRUD, видят все организации.
    - B2B-клиенты: только чтение своей организации (фильтруется в queryset).
    - CUSTOMER: 403 на list/retrieve (IsEmployeeOrB2B блокирует).
    - Анон: 401.

    Пермишены:
    - list/retrieve — IsEmployeeOrB2B (CUSTOMER → 403, Анон → 401).
    - create/update/partial_update/destroy — IsActiveEmployee.
    """

    serializer_class = OrganizationSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsEmployeeOrB2B()]
        return [IsActiveEmployee()]

    def get_queryset(self):
        user = self.request.user
        if user.is_staff:
            return Organization.objects.all()
        try:
            profile = user.profile  # type: ignore[union-attr]
        except AttributeError:
            return Organization.objects.none()

        if profile.account_type in ("EMPLOYEE", "ADMIN"):
            return Organization.objects.all()
        if profile.account_type == "B2B" and profile.organization_id:
            return Organization.objects.filter(pk=profile.organization_id)
        return Organization.objects.none()
