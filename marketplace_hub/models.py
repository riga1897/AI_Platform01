"""
Модели хаба российских маркетплейсов.

MarketplaceSyncLog   — лог каждой операции импорта товаров.
MarketplacePriceSnapshot — снимок цен по поисковому запросу.
"""

from __future__ import annotations

from decimal import Decimal

from django.db import models

MARKETPLACE_CHOICES: list[tuple[str, str]] = [
    ("wb", "Wildberries"),
    ("ozon", "Ozon"),
    ("yandex_market", "Яндекс.Маркет"),
    ("megamarket", "Мегамаркет"),
    ("aliexpress", "AliExpress"),
    ("avito", "Авито"),
    ("kazan_express", "KazanExpress"),
]


class MarketplaceSyncLog(models.Model):
    STATUS_CHOICES: list[tuple[str, str]] = [
        ("success", "Успешно"),
        ("partial", "Частично"),
        ("failed", "Ошибка"),
    ]

    marketplace = models.CharField(
        max_length=30,
        choices=MARKETPLACE_CHOICES,
        verbose_name="Маркетплейс",
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        verbose_name="Статус",
    )
    imported_count = models.IntegerField(default=0, verbose_name="Импортировано")
    error_count = models.IntegerField(default=0, verbose_name="Ошибок")
    message = models.TextField(blank=True, verbose_name="Сообщение")
    warnings = models.TextField(blank=True, verbose_name="Предупреждения")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата")

    class Meta:
        verbose_name = "Лог синхронизации"
        verbose_name_plural = "Логи синхронизации"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        ts = self.created_at.strftime("%Y-%m-%d %H:%M") if self.created_at else "—"
        return f"{self.marketplace} | {self.status} | {ts}"


class MarketplacePriceSnapshot(models.Model):
    marketplace = models.CharField(
        max_length=30,
        choices=MARKETPLACE_CHOICES,
        verbose_name="Маркетплейс",
    )
    sku = models.CharField(max_length=200, verbose_name="SKU/Артикул")
    name = models.CharField(max_length=500, verbose_name="Название")
    brand = models.CharField(max_length=200, blank=True, verbose_name="Бренд")
    query = models.CharField(max_length=500, verbose_name="Поисковый запрос")
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Цена",
    )
    price_original = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="Цена без скидки",
    )
    rating = models.FloatField(null=True, blank=True, verbose_name="Рейтинг")
    reviews_count = models.IntegerField(null=True, blank=True, verbose_name="Отзывов")
    url = models.URLField(blank=True, max_length=1000, verbose_name="Ссылка")
    timestamp = models.DateTimeField(auto_now_add=True, verbose_name="Время снимка")

    class Meta:
        verbose_name = "Снимок цены"
        verbose_name_plural = "Снимки цен"
        ordering = ["-timestamp"]

    def __str__(self) -> str:
        return f"{self.marketplace}/{self.sku} | {self.price}"
