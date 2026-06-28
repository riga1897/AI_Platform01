"""
Модели данных для приложения network.

Содержит модели:
- TimestampedModel: абстрактная модель с полями created_at / updated_at.
- ContactInfoModel: абстрактная модель с контактными данными.
- NetworkNode: узел сети по продаже электроники.
- Category: категория товаров с иерархией.
- Product: продукт, связанный с узлом сети.
- Order / OrderItem: заказ покупателя у узла сети.
- Inventory / StockMovement: остатки и движение товара на узле.
- ReturnRequest: заявка на возврат товара.
- Organization: B2B-организация (ИНН/КПП, юридический адрес).
- UserProfile: расширенный профиль пользователя (роли, 2FA, лояльность, 152-ФЗ).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.contrib.auth import get_user_model
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils.text import slugify

from network.services.hierarchy import calculate_hierarchy_level
from network.services.validation import (
    validate_factory_has_no_supplier,
    validate_no_circular_dependency,
    validate_non_factory_has_supplier,
)

User = get_user_model()


class TimestampedModel(models.Model):
    """Абстрактная модель с автоматическими полями времени создания и обновления."""

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Время создания",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Время обновления",
    )

    class Meta:
        abstract = True


class ContactInfoModel(models.Model):
    """Абстрактная модель с контактными данными."""

    email = models.EmailField(verbose_name="Email")
    country = models.CharField(max_length=100, verbose_name="Страна")
    city = models.CharField(max_length=100, verbose_name="Город")
    street = models.CharField(max_length=200, verbose_name="Улица")
    house_number = models.CharField(max_length=20, verbose_name="Номер дома")

    class Meta:
        abstract = True


class NetworkNode(TimestampedModel, ContactInfoModel):
    """
    Модель узла сети по продаже электроники.

    Представляет звено иерархической структуры сети.
    Типы узлов: завод, розничная сеть, индивидуальный предприниматель.
    """

    class NodeType(models.TextChoices):
        FACTORY = "FACTORY", "Завод"
        RETAIL_NETWORK = "RETAIL_NETWORK", "Розничная сеть"
        INDIVIDUAL_ENTREPRENEUR = "INDIVIDUAL_ENTREPRENEUR", "Индивидуальный предприниматель"

    name = models.CharField(max_length=255, verbose_name="Название")
    node_type = models.CharField(
        max_length=30,
        choices=NodeType.choices,
        verbose_name="Тип узла",
    )
    hierarchy_level = models.IntegerField(
        default=0,
        editable=False,
        verbose_name="Уровень иерархии",
    )
    supplier = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="clients",
        verbose_name="Поставщик",
    )
    debt = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Задолженность перед поставщиком",
    )

    class Meta(TimestampedModel.Meta, ContactInfoModel.Meta):
        verbose_name = "Звено сети"
        verbose_name_plural = "Звенья сети"
        ordering = ["hierarchy_level", "name"]

    def __str__(self) -> str:
        return f"{self.get_node_type_display()} - {self.name}"  # type: ignore[attr-defined]

    def clean(self) -> None:
        super().clean()
        validate_factory_has_no_supplier(self)
        validate_non_factory_has_supplier(self)
        validate_no_circular_dependency(self)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.full_clean()
        self.hierarchy_level = calculate_hierarchy_level(self)
        super().save(*args, **kwargs)


class Category(models.Model):
    """
    Категория товаров с поддержкой иерархии.

    Поддерживает дерево категорий произвольной глубины
    через self-referencing FK parent → children.
    """

    name = models.CharField(max_length=200, verbose_name="Название")
    slug = models.SlugField(max_length=200, unique=True, verbose_name="Slug")
    description = models.TextField(blank=True, verbose_name="Описание")
    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children",
        verbose_name="Родительская категория",
    )

    class Meta:
        verbose_name = "Категория"
        verbose_name_plural = "Категории"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self.slug:
            self.slug = slugify(self.name, allow_unicode=True)
        super().save(*args, **kwargs)

    @property
    def full_path(self) -> str:
        """Полный путь категории: Электроника > Смартфоны."""
        parts: list[str] = [self.name]
        node = self.parent
        while node is not None:
            parts.insert(0, node.name)
            node = node.parent
        return " > ".join(parts)


class Product(models.Model):
    """
    Модель продукта, связанного с узлом сети.

    Каждый продукт принадлежит определённому звену сети.
    Содержит полную информацию для AI-сценариев: описание, цену, остатки.
    """

    class Currency(models.TextChoices):
        RUB = "RUB", "Рубль ₽"
        USD = "USD", "Доллар $"
        EUR = "EUR", "Евро €"

    name = models.CharField(max_length=255, verbose_name="Название")
    model = models.CharField(max_length=100, verbose_name="Модель")
    release_date = models.DateField(verbose_name="Дата выхода на рынок")
    network_node = models.ForeignKey(
        NetworkNode,
        on_delete=models.CASCADE,
        related_name="products",
        verbose_name="Звено сети",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
        verbose_name="Категория",
    )
    description = models.TextField(blank=True, verbose_name="Описание")
    brand = models.CharField(max_length=100, blank=True, verbose_name="Бренд")
    sku = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        verbose_name="Артикул (SKU)",
    )
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Цена",
    )
    currency = models.CharField(
        max_length=3,
        choices=Currency.choices,
        default=Currency.RUB,
        verbose_name="Валюта",
    )
    stock = models.PositiveIntegerField(default=0, verbose_name="Остаток на складе")
    image_url = models.URLField(blank=True, verbose_name="Ссылка на изображение")

    class Meta:
        verbose_name = "Продукт"
        verbose_name_plural = "Продукты"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.model})"


class Order(TimestampedModel):
    """
    Заказ покупателя у узла сети.

    buyer — связь с User (до этапа 0.5a используется напрямую;
    после 0.5a будет дополнен моделью Customer/Profile).
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Ожидает подтверждения"
        CONFIRMED = "CONFIRMED", "Подтверждён"
        SHIPPED = "SHIPPED", "Отправлен"
        DELIVERED = "DELIVERED", "Доставлен"
        CANCELLED = "CANCELLED", "Отменён"
        PAID_TEST = "PAID_TEST", "Оплачен (тестовый режим СБП)"

    class Currency(models.TextChoices):
        RUB = "RUB", "Рубль ₽"
        USD = "USD", "Доллар $"
        EUR = "EUR", "Евро €"

    buyer = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
        verbose_name="Покупатель",
    )
    seller_node = models.ForeignKey(
        NetworkNode,
        on_delete=models.PROTECT,
        related_name="sales",
        verbose_name="Узел-продавец",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Статус",
    )
    total_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Сумма заказа",
    )
    currency = models.CharField(
        max_length=3,
        choices=Currency.choices,
        default=Currency.RUB,
        verbose_name="Валюта",
    )
    note = models.TextField(blank=True, verbose_name="Примечание")

    class Meta:
        verbose_name = "Заказ"
        verbose_name_plural = "Заказы"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Заказ #{self.pk} — {self.seller_node.name} ({self.status})"


class OrderItem(models.Model):
    """Позиция в заказе: продукт, количество и цена на момент заказа."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Заказ",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="order_items",
        verbose_name="Продукт",
    )
    quantity = models.PositiveIntegerField(default=1, verbose_name="Количество")
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Цена за единицу",
    )

    class Meta:
        verbose_name = "Позиция заказа"
        verbose_name_plural = "Позиции заказа"

    def __str__(self) -> str:
        return f"{self.product.name} × {self.quantity}"

    @property
    def line_total(self) -> Decimal:
        """Сумма по позиции."""
        return self.unit_price * self.quantity


class Inventory(models.Model):
    """
    Остаток конкретного товара на конкретном узле сети.

    Уникален по паре (node, product).
    """

    node = models.ForeignKey(
        NetworkNode,
        on_delete=models.CASCADE,
        related_name="inventory",
        verbose_name="Узел сети",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="inventory",
        verbose_name="Продукт",
    )
    quantity = models.PositiveIntegerField(default=0, verbose_name="Количество")
    min_stock_level = models.PositiveIntegerField(
        default=5,
        verbose_name="Минимальный остаток (порог alert)",
    )

    class Meta:
        verbose_name = "Остаток на складе"
        verbose_name_plural = "Остатки на складах"
        unique_together = [("node", "product")]

    def __str__(self) -> str:
        return f"{self.node.name} / {self.product.name}: {self.quantity} шт."

    @property
    def is_low_stock(self) -> bool:
        """Остаток ниже порога — нужно пополнение."""
        return self.quantity <= self.min_stock_level


class StockMovement(TimestampedModel):
    """
    Движение товара на складе узла.

    Тип IN — поступление, OUT — расход, ADJUSTMENT — корректировка.
    """

    class MovementType(models.TextChoices):
        IN = "IN", "Поступление"
        OUT = "OUT", "Расход"
        ADJUSTMENT = "ADJUSTMENT", "Корректировка"

    inventory = models.ForeignKey(
        Inventory,
        on_delete=models.CASCADE,
        related_name="movements",
        verbose_name="Запись остатка",
    )
    movement_type = models.CharField(
        max_length=20,
        choices=MovementType.choices,
        verbose_name="Тип движения",
    )
    quantity = models.IntegerField(verbose_name="Количество (+ поступление, - расход)")
    note = models.TextField(blank=True, verbose_name="Примечание")
    order_item = models.ForeignKey(
        OrderItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
        verbose_name="Позиция заказа (если привязано)",
    )

    class Meta:
        verbose_name = "Движение товара"
        verbose_name_plural = "Движения товара"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.get_movement_type_display()} {self.quantity} шт. — {self.inventory}"  # type: ignore[attr-defined]


class ReturnRequest(TimestampedModel):
    """
    Заявка на возврат товара.

    Связана с заказом (опционально) и продуктом.
    Используется в AI-сценарии автоматической обработки возвратов (этап 4).
    """

    class Reason(models.TextChoices):
        DEFECT = "DEFECT", "Брак / заводской дефект"
        NOT_AS_DESCRIBED = "NOT_AS_DESCRIBED", "Не соответствует описанию"
        CHANGED_MIND = "CHANGED_MIND", "Передумал / не подошло"
        WARRANTY = "WARRANTY", "Гарантийный случай"
        OTHER = "OTHER", "Другое"

    class Status(models.TextChoices):
        PENDING = "PENDING", "На рассмотрении"
        APPROVED = "APPROVED", "Одобрен"
        REJECTED = "REJECTED", "Отклонён"
        COMPLETED = "COMPLETED", "Завершён"

    order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="return_requests",
        verbose_name="Заказ",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="return_requests",
        verbose_name="Продукт",
    )
    buyer = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="return_requests",
        verbose_name="Покупатель",
    )
    node = models.ForeignKey(
        NetworkNode,
        on_delete=models.PROTECT,
        related_name="return_requests",
        verbose_name="Узел сети",
    )
    reason = models.CharField(
        max_length=30,
        choices=Reason.choices,
        verbose_name="Причина возврата",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Статус",
    )
    description = models.TextField(verbose_name="Описание проблемы")
    resolution_note = models.TextField(blank=True, verbose_name="Решение (ответ магазина)")

    class Meta:
        verbose_name = "Заявка на возврат"
        verbose_name_plural = "Заявки на возврат"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Возврат #{self.pk} — {self.product.name} ({self.get_status_display()})"  # type: ignore[attr-defined]


class Organization(TimestampedModel):
    """
    B2B-организация.

    Используется для привязки B2B-пользователей к юридическому лицу.
    Поля: название, ИНН (10 цифр), КПП (9 цифр), юридический адрес,
    контактное лицо, контактные email и телефон.
    price_tier: ценовой уровень организации (RETAIL/BRONZE/SILVER/GOLD).
    """

    class PriceTier(models.TextChoices):
        RETAIL = "RETAIL", "Розничный"
        BRONZE = "BRONZE", "Бронза (−5%)"
        SILVER = "SILVER", "Серебро (−10%)"
        GOLD = "GOLD", "Золото (−15%)"

    name = models.CharField(max_length=255, verbose_name="Название организации")
    inn = models.CharField(
        max_length=12,
        unique=True,
        verbose_name="ИНН",
        help_text="10 цифр для юрлиц, 12 для ИП",
        validators=[
            RegexValidator(
                regex=r"^\d{10}(\d{2})?$",
                message="ИНН должен содержать 10 цифр (юрлицо) или 12 цифр (ИП).",
            )
        ],
    )
    kpp = models.CharField(
        max_length=9,
        blank=True,
        verbose_name="КПП",
        help_text="9 цифр (только для юрлиц)",
        validators=[
            RegexValidator(
                regex=r"^(\d{9})?$",
                message="КПП должен содержать ровно 9 цифр или быть пустым.",
            )
        ],
    )
    legal_address = models.CharField(max_length=500, verbose_name="Юридический адрес")
    contact_person = models.CharField(max_length=255, verbose_name="Контактное лицо")
    contact_email = models.EmailField(verbose_name="Контактный email")
    contact_phone = models.CharField(max_length=30, blank=True, verbose_name="Контактный телефон")
    price_tier = models.CharField(
        max_length=10,
        choices=PriceTier.choices,
        default=PriceTier.RETAIL,
        verbose_name="Ценовой уровень",
        help_text="Оптовый уровень: RETAIL — розничная цена, BRONZE −5%, SILVER −10%, GOLD −15%.",
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Активна",
        help_text="Неактивные организации не получают корпоративный доступ к AI Shop.",
    )

    class Meta:
        verbose_name = "Организация"
        verbose_name_plural = "Организации"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} (ИНН {self.inn})"


class OrganizationInvite(TimestampedModel):
    """
    Приглашение сотрудника в организацию.

    Администратор Organization приглашает сотрудника по email.
    Если пользователь с таким email уже существует — инвайт принимается мгновенно.
    Если нет — сохраняется pending-приглашение до момента регистрации.
    """

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="invites",
        verbose_name="Организация",
    )
    email = models.EmailField(verbose_name="Email приглашённого")
    invited_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_invites",
        verbose_name="Кто пригласил",
    )
    accepted = models.BooleanField(default=False, verbose_name="Принято")
    accepted_at = models.DateTimeField(null=True, blank=True, verbose_name="Дата принятия")

    class Meta:
        verbose_name = "Приглашение в организацию"
        verbose_name_plural = "Приглашения в организацию"
        unique_together = [("organization", "email")]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        status_str = "принято" if self.accepted else "ожидает"
        return f"Инвайт {self.email} → {self.organization.name} [{status_str}]"


class UserProfile(models.Model):
    """
    Расширенный профиль пользователя.

    Привязан к стандартной модели User через OneToOneField.
    Хранит тип аккаунта и дополнительные атрибуты для ролевой модели:
    - CUSTOMER: розничный покупатель
    - B2B: оптовый покупатель (организация)
    - EMPLOYEE: сотрудник узла сети
    - ADMIN: администратор

    Поля 0.5b:
    - organization: привязка к B2B-организации
    - two_factor_enabled: TOTP активирован
    - loyalty_points: накопленные баллы лояльности
    - consent_date: дата принятия согласия (152-ФЗ)
    - data_deletion_requested: запрошено удаление данных
    """

    class AccountType(models.TextChoices):
        CUSTOMER = "CUSTOMER", "Покупатель"
        B2B = "B2B", "B2B-клиент"
        EMPLOYEE = "EMPLOYEE", "Сотрудник"
        ADMIN = "ADMIN", "Администратор"

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="Пользователь",
    )
    account_type = models.CharField(
        max_length=20,
        choices=AccountType.choices,
        default=AccountType.CUSTOMER,
        verbose_name="Тип аккаунта",
    )
    node = models.ForeignKey(
        NetworkNode,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employees",
        verbose_name="Узел сети (для сотрудников)",
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="members",
        verbose_name="Организация (для B2B)",
    )
    phone = models.CharField(
        max_length=30,
        blank=True,
        verbose_name="Телефон",
    )
    two_factor_enabled = models.BooleanField(
        default=False,
        verbose_name="2FA включена",
    )
    loyalty_points = models.IntegerField(
        default=0,
        verbose_name="Баллы лояльности",
    )
    consent_date = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Дата принятия согласия (152-ФЗ)",
    )
    data_deletion_requested = models.BooleanField(
        default=False,
        verbose_name="Запрошено удаление данных",
    )
    notify_wishlist_available = models.BooleanField(
        default=True,
        verbose_name="Уведомлять о появлении товаров из вишлиста",
        help_text=(
            "Если True — пользователь получает email, когда товар из вишлиста "
            "снова появляется в наличии."
        ),
    )
    notify_wishlist_price_drop = models.BooleanField(
        default=True,
        verbose_name="Уведомлять о снижении цены на товары из вишлиста",
        help_text=(
            "Если True — пользователь получает email, когда цена на товар из вишлиста "
            "снижается на заданный процент (PRICE_DROP_THRESHOLD_PCT, по умолчанию 10%)."
        ),
    )

    class Meta:
        verbose_name = "Профиль пользователя"
        verbose_name_plural = "Профили пользователей"

    def __str__(self) -> str:
        return f"{self.user.username} [{self.get_account_type_display()}]"  # type: ignore[attr-defined]


class Wishlist(TimestampedModel):
    """
    Вишлист пользователя — список желаемых покупок.

    Один вишлист на пользователя (OneToOne).
    Используется AI-ассистентом для персональных рекомендаций.
    """

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="wishlist",
        verbose_name="Пользователь",
    )
    consent_aggregate_demand = models.BooleanField(
        default=False,
        verbose_name="Согласие на агрегаты спроса",
        help_text=(
            "Согласие пользователя на участие его вишлиста в обезличенной "
            "сетевой аналитике спроса. Пользователь может отключить через API."
        ),
    )
    consent_aggregate_demand_set = models.BooleanField(
        default=False,
        verbose_name="Выбор по агрегатам сделан",
        help_text=(
            "True, если пользователь явно сделал выбор (opt-in или opt-out) "
            "по участию в обезличенной аналитике спроса. False означает, что "
            "экран выбора ещё не был показан или пользователь не ответил."
        ),
    )

    class Meta:
        verbose_name = "Вишлист"
        verbose_name_plural = "Вишлисты"

    def __str__(self) -> str:
        return f"Вишлист {self.user.username}"


class WishlistItem(TimestampedModel):
    """
    Товар в вишлисте пользователя.

    Содержит название, цену, приоритет и статус покупки.
    """

    class Priority(models.TextChoices):
        HIGH = "HIGH", "Высокий"
        MEDIUM = "MEDIUM", "Средний"
        LOW = "LOW", "Низкий"

    class Status(models.TextChoices):
        WANT = "WANT", "Хочу купить"
        BOUGHT = "BOUGHT", "Куплено"
        SKIPPED = "SKIPPED", "Отложено"

    wishlist = models.ForeignKey(
        Wishlist,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Вишлист",
    )
    product = models.ForeignKey(
        "network.Product",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_index=True,
        related_name="wishlist_items",
        verbose_name="Товар каталога",
        help_text=(
            "Опциональная привязка к товару каталога. Заполняется автоматически, "
            "если позиция добавлена из AI Shop. Свободный ввод по строке оставляет NULL."
        ),
    )
    name = models.CharField(max_length=255, verbose_name="Название товара")
    url = models.URLField(blank=True, verbose_name="Ссылка на товар")
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Цена (₽)",
    )
    priority = models.CharField(
        max_length=10,
        choices=Priority.choices,
        default=Priority.MEDIUM,
        verbose_name="Приоритет",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.WANT,
        verbose_name="Статус",
    )
    notes = models.TextField(blank=True, verbose_name="Заметки")
    target_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="Целевая цена",
        help_text=(
            "Желаемая цена покупки. Когда текущая цена упадёт до этого значения "
            "или ниже, пользователь получит email-уведомление."
        ),
    )
    last_notified_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Последнее уведомление о наличии",
        help_text=(
            "Дата последней отправки email-уведомления о появлении товара в наличии. "
            "Используется для дедупликации: повторное уведомление не раньше 24 часов."
        ),
    )
    price_notified_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Уведомлено о целевой цене",
        help_text=(
            "Дата последней отправки email-уведомления о достижении целевой цены. "
            "Повторное уведомление отправляется не раньше чем через 7 дней."
        ),
    )
    price_drop_notified_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Последнее уведомление о снижении цены",
        help_text=(
            "Дата последней отправки email-уведомления о значительном снижении цены "
            "(на PRICE_DROP_THRESHOLD_PCT% и более). Повторное уведомление — не раньше 24 часов."
        ),
    )

    class Meta:
        verbose_name = "Товар в вишлисте"
        verbose_name_plural = "Товары в вишлисте"

    def __str__(self) -> str:
        return f"{self.name} ({self.get_priority_display()})"  # type: ignore[attr-defined]


class RFQ(TimestampedModel):
    """
    Заявка на поставку (Request for Quotation).

    Создаётся закупщиком (Organization) и адресуется поставщику (NetworkNode).
    Поставщик может принять или отклонить заявку.
    """

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Черновик"
        SUBMITTED = "SUBMITTED", "Отправлена"
        ACCEPTED = "ACCEPTED", "Принята"
        REJECTED = "REJECTED", "Отклонена"
        CANCELLED = "CANCELLED", "Отменена"

    supplier_node = models.ForeignKey(
        NetworkNode,
        on_delete=models.PROTECT,
        related_name="incoming_rfqs",
        verbose_name="Поставщик (узел сети)",
    )
    buyer_org = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="rfqs",
        verbose_name="Закупщик (организация)",
    )
    buyer_user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rfqs",
        verbose_name="Пользователь-закупщик",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        verbose_name="Статус",
    )
    note = models.TextField(blank=True, verbose_name="Примечание")
    supplier_note = models.TextField(blank=True, verbose_name="Ответ поставщика")

    class Meta:
        verbose_name = "Заявка на поставку (RFQ)"
        verbose_name_plural = "Заявки на поставку (RFQ)"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"RFQ #{self.pk} — {self.buyer_org.name} → {self.supplier_node.name} ({self.get_status_display()})"  # type: ignore[attr-defined]


class RFQItem(models.Model):
    """Позиция заявки на поставку: продукт и желаемое количество."""

    rfq = models.ForeignKey(
        RFQ,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Заявка на поставку",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="rfq_items",
        verbose_name="Продукт",
    )
    quantity = models.PositiveIntegerField(default=1, verbose_name="Количество")
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Желаемая цена за единицу",
    )
    note = models.TextField(blank=True, verbose_name="Примечание по позиции")

    class Meta:
        verbose_name = "Позиция заявки RFQ"
        verbose_name_plural = "Позиции заявок RFQ"

    def __str__(self) -> str:
        return f"{self.product.name} × {self.quantity} (RFQ #{self.rfq_id})"

    @property
    def line_total(self) -> Decimal:
        return self.unit_price * self.quantity


class PriceTierChangeLog(models.Model):
    """
    Журнал изменений ценового тира B2B-организации.

    Каждое изменение тира (PATCH set-tier) пишется в эту таблицу.
    Используется поставщиками и администраторами для аудита.
    """

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="tier_change_logs",
        verbose_name="Организация",
    )
    changed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tier_changes_made",
        verbose_name="Кто изменил",
    )
    old_tier = models.CharField(
        max_length=10,
        choices=Organization.PriceTier.choices,
        verbose_name="Предыдущий тир",
    )
    new_tier = models.CharField(
        max_length=10,
        choices=Organization.PriceTier.choices,
        verbose_name="Новый тир",
    )
    reason = models.TextField(
        blank=True,
        default="",
        verbose_name="Причина изменения",
        help_text="Необязательное пояснение для клиента (например, «Достигнут объём», «Задержка платежа»).",
    )
    changed_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Время изменения",
        db_index=True,
    )

    class Meta:
        verbose_name = "История изменения тира"
        verbose_name_plural = "История изменений тира"
        ordering = ["-changed_at"]

    def __str__(self) -> str:
        changed_by_str = str(self.changed_by) if self.changed_by else "system"
        return f"{self.organization.name}: {self.old_tier} → {self.new_tier} by {changed_by_str}"


class LoginAudit(models.Model):
    """
    Журнал попыток входа.

    Каждая попытка входа (успешная и неуспешная) пишется в эту таблицу.
    Используется для антифрода (1.9) и показа пользователю истории входов.

    Поля:
    - user: пользователь (null для неуспешных попыток с неизвестным логином)
    - ip_address: IP-адрес клиента (с учётом X-Forwarded-For)
    - user_agent: User-Agent браузера / клиента
    - timestamp: время попытки (auto)
    - success: результат (True — вход успешен, False — отказ)
    - failure_reason: причина отказа (blank при success=True)
    """

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="login_audits",
        verbose_name="Пользователь",
    )
    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
        verbose_name="IP-адрес",
    )
    user_agent = models.TextField(
        blank=True,
        verbose_name="User-Agent",
    )
    timestamp = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Время",
        db_index=True,
    )
    success = models.BooleanField(
        verbose_name="Успешный вход",
        db_index=True,
    )
    failure_reason = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="Причина отказа",
    )

    class Meta:
        verbose_name = "Аудит входа"
        verbose_name_plural = "Аудит входов"
        ordering = ["-timestamp"]

    def __str__(self) -> str:
        result = "OK" if self.success else "FAIL"
        user_str = str(self.user) if self.user else "anonymous"
        return f"[{result}] {user_str} @ {self.ip_address} ({self.timestamp})"
