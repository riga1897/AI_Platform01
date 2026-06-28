"""
Настройки админ-панели для приложения network.

Регистрирует все модели домена с кастомизированным отображением.
"""

from __future__ import annotations

from decimal import Decimal

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.html import format_html, mark_safe  # type: ignore[attr-defined]
from django.utils.text import Truncator

from network.models import (
    Category,
    Inventory,
    LoginAudit,
    NetworkNode,
    Order,
    OrderItem,
    Organization,
    OrganizationInvite,
    PriceTierChangeLog,
    Product,
    RFQ,
    RFQItem,
    ReturnRequest,
    StockMovement,
    UserProfile,
    Wishlist,
    WishlistItem,
)

User = get_user_model()


class ProductCategoryFilter(admin.SimpleListFilter):
    """
    Фильтр товаров по категории.

    Показывает только категории с товарами. Пункт «⚠ Без категории»
    появляется динамически — только если такие товары реально существуют.
    """

    title = "Категория"
    parameter_name = "category"

    def lookups(self, request: HttpRequest, model_admin: admin.ModelAdmin) -> list[tuple[str, str]]:  # type: ignore[type-arg]
        result: list[tuple[str, str]] = [
            (str(c.pk), c.name) for c in Category.objects.filter(products__isnull=False).distinct().order_by("name")
        ]
        if Product.objects.filter(category__isnull=True).exists():
            result.insert(0, ("__none__", "⚠ Без категории"))
        return result

    def queryset(self, request: HttpRequest, queryset: QuerySet[Product]) -> QuerySet[Product]:
        if self.value() == "__none__":
            return queryset.filter(category__isnull=True)
        if self.value():
            return queryset.filter(category__pk=self.value())  # type: ignore[misc]
        return queryset


class ProductInline(admin.TabularInline):  # type: ignore[type-arg]
    """Инлайн-отображение продуктов в карточке узла сети."""

    model = Product
    extra = 0
    fields = ["name", "model", "sku", "brand", "price", "currency", "stock"]
    show_change_link = True


class OrderItemInline(admin.TabularInline):  # type: ignore[type-arg]
    """Инлайн-отображение позиций в заказе."""

    model = OrderItem
    extra = 0
    fields = ["product", "quantity", "unit_price"]


@admin.register(NetworkNode)
class NetworkNodeAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для модели NetworkNode."""

    list_display = ["name", "node_type", "hierarchy_level", "link_to_supplier", "debt", "city", "country", "created_at"]
    list_filter = ["city", "node_type", "hierarchy_level"]
    search_fields = ["name", "city", "country"]
    list_select_related = ["supplier"]
    readonly_fields = ["hierarchy_level", "created_at", "updated_at"]
    inlines = [ProductInline]
    actions = ["clear_debt"]

    fieldsets = [
        (None, {"fields": ("name", "node_type", "hierarchy_level")}),
        ("Поставщик и задолженность", {"fields": ("supplier", "debt")}),
        ("Контактные данные", {"fields": ("email", "country", "city", "street", "house_number")}),
        ("Системные поля", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    ]

    class Media:
        css: dict[str, tuple[str]] = {"all": ("admin/css/custom_admin.css",)}

    @admin.display(description="Поставщик")
    def link_to_supplier(self, obj: NetworkNode) -> str:
        if obj.supplier:
            url = f"/admin/network/networknode/{obj.supplier.pk}/change/"
            return format_html('<a href="{}">{}</a>', url, obj.supplier.name)
        return "—"

    @admin.action(description="Очистить задолженность перед поставщиком")
    def clear_debt(self, request: HttpRequest, queryset: QuerySet[NetworkNode]) -> None:
        updated: int = queryset.update(debt=Decimal("0.00"))
        self.message_user(request, f"Задолженность очищена у {updated} объектов.")


class CategoryParentFilter(admin.SimpleListFilter):
    """
    Фильтр категорий по родительской категории.

    Показывает только реально используемые родительские категории.
    Пункт «Без родителя» появляется динамически — только если такие категории есть.
    """

    title = "Родительская категория"
    parameter_name = "parent"

    def lookups(self, request: HttpRequest, model_admin: admin.ModelAdmin) -> list[tuple[str, str]]:  # type: ignore[type-arg]
        parents = Category.objects.filter(children__isnull=False).distinct().order_by("name")
        result: list[tuple[str, str]] = [(str(c.pk), c.name) for c in parents]
        if Category.objects.filter(parent__isnull=True).exists():
            result.insert(0, ("__none__", "Без родителя"))
        return result

    def queryset(self, request: HttpRequest, queryset: QuerySet[Category]) -> QuerySet[Category]:
        if self.value() == "__none__":
            return queryset.filter(parent__isnull=True)
        if self.value():
            return queryset.filter(parent__pk=self.value())  # type: ignore[misc]
        return queryset


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для модели Category."""

    list_display = ["name", "slug", "parent", "description_display", "products_count"]
    list_filter = [CategoryParentFilter]
    search_fields = ["name", "slug", "description"]
    prepopulated_fields = {"slug": ("name",)}
    list_select_related = ["parent"]

    fieldsets = [
        (None, {"fields": ("name", "slug", "parent")}),
        ("Описание", {"fields": ("description",), "classes": ("collapse",)}),
    ]

    class Media:
        css: dict[str, tuple[str]] = {"all": ("admin/css/custom_admin.css",)}

    @admin.display(description="Описание")
    def description_display(self, obj: Category) -> str:
        if not obj.description:
            return "—"
        short = Truncator(obj.description).chars(60)
        if len(obj.description) <= 60:
            return short
        return format_html(
            "<details><summary>{}</summary>{}</details>",
            short,
            obj.description,
        )

    @admin.display(description="Товаров")
    def products_count(self, obj: Category) -> int:
        return obj.products.count()  # type: ignore[union-attr]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для модели Product."""

    list_display = [
        "name",
        "model",
        "sku",
        "brand",
        "category_display",
        "description_display",
        "price",
        "currency",
        "stock",
        "network_node",
    ]
    list_filter = [ProductCategoryFilter, "currency", "network_node"]
    search_fields = ["name", "model", "sku", "brand", "description"]
    list_select_related = ["network_node", "category"]

    class Media:
        css: dict[str, tuple[str]] = {"all": ("admin/css/custom_admin.css",)}

    fieldsets = [
        (None, {"fields": ("name", "model", "sku", "brand", "release_date")}),
        ("Категория", {"fields": ("category", "image_url")}),
        ("Описание товара", {"fields": ("description",), "classes": ("collapse",)}),
        ("Цена и остатки", {"fields": ("price", "currency", "stock")}),
        ("Узел сети", {"fields": ("network_node",)}),
    ]

    def get_form(self, request: HttpRequest, obj: Product | None = None, **kwargs):  # type: ignore[override]
        form = super().get_form(request, obj, **kwargs)
        if "category" in form.base_fields:
            form.base_fields["category"].widget.can_delete_related = False
        return form

    @admin.display(description="Категория")
    def category_display(self, obj: Product) -> str:
        if not obj.category:
            return mark_safe('<span style="color:red;font-weight:bold">⚠ Нет категории</span>')  # type: ignore[no-any-return]
        return obj.category.name

    @admin.display(description="Описание")
    def description_display(self, obj: Product) -> str:
        if not obj.description:
            return "—"
        short = Truncator(obj.description).chars(60)
        if len(obj.description) <= 60:
            return short
        return format_html(
            "<details><summary>{}</summary>{}</details>",
            short,
            obj.description,
        )


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для модели Order."""

    list_display = ["id", "buyer", "seller_node", "status", "total_amount", "currency", "created_at"]
    list_filter = ["status", "currency", "seller_node"]
    search_fields = ["buyer__username", "seller_node__name"]
    list_select_related = ["buyer", "seller_node"]
    readonly_fields = ["created_at", "updated_at"]
    inlines = [OrderItemInline]


@admin.register(Inventory)
class InventoryAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для остатков."""

    list_display = ["node", "product", "quantity", "min_stock_level", "is_low_stock_display"]
    list_filter = ["node"]
    search_fields = ["node__name", "product__name"]
    list_select_related = ["node", "product"]

    @admin.display(description="Низкий остаток", boolean=True)
    def is_low_stock_display(self, obj: Inventory) -> bool:
        return obj.is_low_stock


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для движений товара."""

    list_display = ["inventory", "movement_type", "quantity", "created_at", "note"]
    list_filter = ["movement_type"]
    list_select_related = ["inventory__node", "inventory__product"]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(ReturnRequest)
class ReturnRequestAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для заявок на возврат."""

    list_display = ["id", "product", "node", "reason", "status", "created_at"]
    list_filter = ["status", "reason", "node"]
    search_fields = ["product__name", "node__name", "description"]
    list_select_related = ["product", "node", "buyer", "order"]
    readonly_fields = ["created_at", "updated_at"]

    fieldsets = [
        (None, {"fields": ("order", "product", "buyer", "node")}),
        ("Причина и статус", {"fields": ("reason", "status", "description", "resolution_note")}),
        ("Системные поля", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    ]


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для B2B-организаций."""

    list_display = ["name", "inn", "kpp", "is_active", "contact_person", "contact_email", "created_at"]
    search_fields = ["name", "inn", "kpp", "contact_person", "contact_email"]
    list_filter = ["is_active"]
    readonly_fields = ["created_at", "updated_at"]

    fieldsets = [
        (None, {"fields": ("name", "inn", "kpp", "is_active")}),
        ("Адрес и контакты", {"fields": ("legal_address", "contact_person", "contact_email", "contact_phone")}),
        ("Системные поля", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    ]


@admin.register(OrganizationInvite)
class OrganizationInviteAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для приглашений в организацию."""

    list_display = ["email", "organization", "accepted", "invited_by", "created_at", "accepted_at"]
    list_filter = ["accepted", "organization"]
    search_fields = ["email", "organization__name", "invited_by__username"]
    list_select_related = ["organization", "invited_by"]
    readonly_fields = ["created_at", "updated_at", "accepted_at"]


@admin.register(LoginAudit)
class LoginAuditAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для журнала аудита входов (только чтение)."""

    list_display = ["id", "user", "ip_address", "success", "failure_reason", "timestamp"]
    list_filter = ["success", "user"]
    search_fields = ["ip_address", "user__username", "user__email"]
    list_select_related = ["user"]
    readonly_fields = [
        "user",
        "ip_address",
        "user_agent",
        "timestamp",
        "success",
        "failure_reason",
    ]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False


class UserProfileInline(admin.StackedInline):  # type: ignore[type-arg]
    """Инлайн-профиль в карточке пользователя."""

    model = UserProfile
    can_delete = False
    verbose_name_plural = "Профиль"
    fk_name = "user"
    fields = [
        "account_type",
        "node",
        "organization",
        "phone",
        "two_factor_enabled",
        "loyalty_points",
        "consent_date",
        "data_deletion_requested",
    ]
    readonly_fields = ["two_factor_enabled", "loyalty_points", "consent_date"]


admin.site.unregister(User)


@admin.register(User)
class UserWithProfileAdmin(DjangoUserAdmin):
    """Расширенный UserAdmin с отображением профиля и 2FA."""

    inlines = [UserProfileInline]
    list_display = [
        "username",
        "email",
        "get_account_type",
        "get_node",
        "get_organization",
        "get_two_factor_enabled",
        "get_loyalty_points",
        "get_data_deletion_requested",
        "is_staff",
        "is_active",
    ]
    list_filter = DjangoUserAdmin.list_filter + (  # type: ignore[operator]
        "profile__account_type",
        "profile__node",
        "profile__data_deletion_requested",
    )
    search_fields = ["username", "email", "profile__phone"]

    def save_model(self, request: HttpRequest, obj: object, form: object, change: bool) -> None:
        """
        Переопределяем save_model для отзыва всех JWT-токенов пользователя
        при смене пароля через Django admin.
        """
        old_password: str | None = None
        if change:
            User = get_user_model()
            try:
                old_password = User.objects.get(pk=obj.pk).password  # type: ignore[attr-defined]
            except User.DoesNotExist:
                pass

        super().save_model(request, obj, form, change)  # type: ignore[arg-type]

        if old_password is not None and old_password != obj.password:  # type: ignore[attr-defined]
            from network.auth_logout import _revoke_all_tokens_for_user

            _revoke_all_tokens_for_user(obj)

    @admin.display(description="Тип аккаунта")
    def get_account_type(self, obj: object) -> str:
        try:
            return obj.profile.get_account_type_display()  # type: ignore[attr-defined, no-any-return]
        except (AttributeError, UserProfile.DoesNotExist):
            return "—"

    @admin.display(description="Узел сети")
    def get_node(self, obj: object) -> str:
        try:
            return str(obj.profile.node) if obj.profile.node else "—"  # type: ignore[attr-defined]
        except (AttributeError, UserProfile.DoesNotExist):
            return "—"

    @admin.display(description="Организация")
    def get_organization(self, obj: object) -> str:
        try:
            return str(obj.profile.organization) if obj.profile.organization else "—"  # type: ignore[attr-defined]
        except (AttributeError, UserProfile.DoesNotExist):
            return "—"

    @admin.display(description="2FA", boolean=True)
    def get_two_factor_enabled(self, obj: object) -> bool:
        try:
            return obj.profile.two_factor_enabled  # type: ignore[attr-defined, no-any-return]
        except (AttributeError, UserProfile.DoesNotExist):
            return False

    @admin.display(description="Баллы")
    def get_loyalty_points(self, obj: object) -> int:
        try:
            return obj.profile.loyalty_points  # type: ignore[attr-defined, no-any-return]
        except (AttributeError, UserProfile.DoesNotExist):
            return 0

    @admin.display(description="Удаление данных", boolean=True)
    def get_data_deletion_requested(self, obj: object) -> bool:
        try:
            return obj.profile.data_deletion_requested  # type: ignore[attr-defined, no-any-return]
        except (AttributeError, UserProfile.DoesNotExist):
            return False


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для профилей пользователей (прямое управление)."""

    list_display = [
        "user",
        "account_type",
        "node",
        "organization",
        "two_factor_enabled",
        "loyalty_points",
        "data_deletion_requested",
        "phone",
    ]
    list_filter = ["account_type", "node", "data_deletion_requested", "two_factor_enabled"]
    search_fields = ["user__username", "user__email", "phone"]
    list_select_related = ["user", "node", "organization"]
    raw_id_fields = ["user", "node", "organization"]
    readonly_fields = ["two_factor_enabled", "loyalty_points", "consent_date"]

    fieldsets = [
        (None, {"fields": ("user", "account_type")}),
        ("Контакты", {"fields": ("phone",)}),
        ("Привязка к сети", {"fields": ("node", "organization")}),
        ("2FA", {"fields": ("two_factor_enabled",)}),
        ("Лояльность и 152-ФЗ", {"fields": ("loyalty_points", "consent_date", "data_deletion_requested")}),
    ]


# ---------------------------------------------------------------------------
# RFQ
# ---------------------------------------------------------------------------


class RFQItemInline(admin.TabularInline):
    """Позиции RFQ внутри карточки заявки."""

    model = RFQItem
    extra = 0
    fields = ["product", "quantity", "unit_price", "note"]
    raw_id_fields = ["product"]


@admin.register(RFQ)
class RFQAdmin(admin.ModelAdmin):
    """Админ-панель для RFQ (заявок на поставку)."""

    list_display = ["id", "buyer_org", "supplier_node", "status", "buyer_user", "created_at"]
    list_filter = ["status", "supplier_node"]
    search_fields = ["buyer_org__name", "supplier_node__name", "buyer_user__username"]
    list_select_related = ["buyer_org", "supplier_node", "buyer_user"]
    raw_id_fields = ["supplier_node", "buyer_org", "buyer_user"]
    readonly_fields = ["created_at", "updated_at"]
    ordering = ["-created_at"]
    inlines = [RFQItemInline]

    fieldsets = [
        (None, {"fields": ("supplier_node", "buyer_org", "buyer_user", "status")}),
        ("Примечания", {"fields": ("note", "supplier_note")}),
        ("Даты", {"fields": ("created_at", "updated_at")}),
    ]


# ---------------------------------------------------------------------------
# Wishlist
# ---------------------------------------------------------------------------


class WishlistItemInlineAdmin(admin.TabularInline):  # type: ignore[type-arg]
    """Инлайн-отображение позиций вишлиста в карточке вишлиста."""

    model = WishlistItem
    extra = 0
    fields = ["name", "url", "price", "target_price", "priority", "status", "price_notified_at"]
    readonly_fields = ["price_notified_at"]
    show_change_link = True


@admin.register(Wishlist)
class WishlistAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для вишлиста."""

    list_display = ["user", "items_count", "consent_aggregate_demand", "created_at"]
    list_filter = ["consent_aggregate_demand"]
    search_fields = ["user__username", "user__email"]
    list_select_related = ["user"]
    readonly_fields = ["created_at", "updated_at"]
    inlines = [WishlistItemInlineAdmin]

    @admin.display(description="Товаров")
    def items_count(self, obj: Wishlist) -> int:
        return obj.items.count()  # type: ignore[union-attr]


@admin.register(WishlistItem)
class WishlistItemAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Настройки админ-панели для позиций вишлиста."""

    list_display = [
        "name",
        "wishlist_user",
        "price",
        "target_price",
        "priority",
        "status",
        "price_notified_at",
        "created_at",
    ]
    list_filter = ["priority", "status", "wishlist__user"]
    search_fields = ["name", "wishlist__user__username", "wishlist__user__email"]
    list_select_related = ["wishlist__user"]
    readonly_fields = ["price_notified_at", "last_notified_at", "created_at", "updated_at"]

    @admin.display(description="Пользователь")
    def wishlist_user(self, obj: WishlistItem) -> str:
        return str(obj.wishlist.user)


# ---------------------------------------------------------------------------
# Price Tier Change Log
# ---------------------------------------------------------------------------


@admin.register(PriceTierChangeLog)
class PriceTierChangeLogAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Журнал изменений ценового тира B2B-организаций (только чтение)."""

    list_display = ["organization", "old_tier", "new_tier", "changed_by", "changed_at"]
    list_filter = ["old_tier", "new_tier"]
    search_fields = ["organization__name"]
    list_select_related = ["organization", "changed_by"]
    readonly_fields = ["organization", "old_tier", "new_tier", "changed_by", "changed_at"]
    ordering = ["-changed_at"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False
