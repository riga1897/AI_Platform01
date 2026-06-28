"""Сериализаторы для вишлиста пользователя."""

from __future__ import annotations

from django.db.models import Case, IntegerField, Value, When
from rest_framework import serializers

from network.models import Product, Wishlist, WishlistItem

_PRIORITY_ORDER = Case(
    When(priority="HIGH", then=Value(0)),
    When(priority="MEDIUM", then=Value(1)),
    When(priority="LOW", then=Value(2)),
    default=Value(3),
    output_field=IntegerField(),
)


class WishlistItemSerializer(serializers.ModelSerializer):
    """Сериализатор позиции вишлиста."""

    priority_display = serializers.CharField(source="get_priority_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        help_text=(
            "Название товара. Необязательно при передаче url — будет заполнено "
            "из маркетплейса автоматически."
        ),
    )
    product = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(),
        required=False,
        allow_null=True,
        help_text=(
            "Опциональный id товара каталога. Если задан — позиция считается "
            "привязанной к каталогу и попадает в обезличенные сетевые агрегаты."
        ),
    )
    product_id = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(),
        source="product",
        required=False,
        allow_null=True,
        write_only=True,
        help_text="Алиас для product (совместимость с AI Shop).",
    )

    def to_internal_value(self, data):
        if hasattr(data, "copy"):
            data = data.copy()
        if isinstance(data, dict) and "product_id" in data and "product" not in data:
            data["product"] = data.get("product_id")
            data.pop("product_id", None)
        return super().to_internal_value(data)

    class Meta:
        model = WishlistItem
        fields = [
            "id",
            "product",
            "product_id",
            "name",
            "url",
            "price",
            "target_price",
            "priority",
            "priority_display",
            "status",
            "status_display",
            "notes",
            "price_notified_at",
            "last_notified_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "price_notified_at", "last_notified_at", "created_at", "updated_at"]


class WishlistSerializer(serializers.ModelSerializer):
    """Сериализатор вишлиста со вложенными товарами.

    Read-only computed fields:
        gdpr_consent_given  — True если UserProfile.consent_date не null.
        consent_pending     — True если GDPR ещё не принято ИЛИ пользователь
                              ещё не сделал явного выбора по аналитике вишлиста
                              (consent_aggregate_demand_set == False).
                              False означает, что оба экрана уже пройдены —
                              показывать их повторно не нужно.
    """

    items = serializers.SerializerMethodField()
    items_count = serializers.IntegerField(source="items.count", read_only=True)
    total_price = serializers.SerializerMethodField()
    consent_pending = serializers.SerializerMethodField()
    gdpr_consent_given = serializers.SerializerMethodField()

    class Meta:
        model = Wishlist
        fields = [
            "id",
            "items",
            "items_count",
            "total_price",
            "consent_aggregate_demand",
            "consent_pending",
            "gdpr_consent_given",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "items",
            "items_count",
            "total_price",
            "consent_pending",
            "gdpr_consent_given",
            "created_at",
            "updated_at",
        ]

    def get_items(self, obj: Wishlist) -> list:
        qs = (
            obj.items.all()
            .annotate(priority_rank=_PRIORITY_ORDER)
            .order_by("priority_rank", "name")
        )
        return WishlistItemSerializer(qs, many=True).data

    def get_total_price(self, obj: Wishlist) -> str:
        total = sum(item.price for item in obj.items.filter(status="WANT"))
        return str(total)

    def get_gdpr_consent_given(self, obj: Wishlist) -> bool:
        from network.models import UserProfile  # noqa: PLC0415
        try:
            return obj.user.profile.consent_date is not None
        except UserProfile.DoesNotExist:
            return False

    def get_consent_pending(self, obj: Wishlist) -> bool:
        """True when the user still needs to go through at least one consent screen.

        Returns False only when BOTH:
        - GDPR consent has been given (consent_date is set), AND
        - User has explicitly made a choice on wishlist analytics
          (consent_aggregate_demand_set is True).
        """
        from network.models import UserProfile  # noqa: PLC0415
        try:
            gdpr_given = obj.user.profile.consent_date is not None
        except UserProfile.DoesNotExist:
            gdpr_given = False
        return not gdpr_given or not obj.consent_aggregate_demand_set

    def update(self, instance: Wishlist, validated_data: dict) -> Wishlist:
        if "consent_aggregate_demand" in validated_data:
            validated_data["consent_aggregate_demand_set"] = True
        return super().update(instance, validated_data)  # type: ignore[return-value]
