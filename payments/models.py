"""
Модели приложения payments.

PaymentAttempt — запись каждой попытки оплаты (СБП или будущих провайдеров).
"""

from __future__ import annotations

from django.conf import settings
from django.db import models


class PaymentAttempt(models.Model):
    """
    Одна попытка оплаты заказа.

    ``attempt_id`` — внешний UUID, который сервер отдаёт клиенту при
    инициализации и по которому клиент опрашивает статус.
    ``order_id`` — nullable FK через Integer (без hard FK, чтобы не создавать
    зависимость между apps при будущей декаплинге).
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Ожидает оплаты"
        COMPLETED = "COMPLETED", "Оплачено (тест)"
        FAILED = "FAILED", "Ошибка"

    attempt_id = models.UUIDField(
        unique=True,
        db_index=True,
        verbose_name="ID попытки (UUID)",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payment_attempts",
        verbose_name="Пользователь",
    )
    order_id = models.IntegerField(
        null=True,
        blank=True,
        db_index=True,
        verbose_name="ID заказа (Order.pk)",
    )
    provider = models.CharField(
        max_length=32,
        default="sbp_mock",
        verbose_name="Провайдер",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
        verbose_name="Статус",
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        verbose_name="Сумма",
    )
    currency = models.CharField(max_length=3, default="RUB", verbose_name="Валюта")
    test_mode = models.BooleanField(default=True, verbose_name="Тестовый режим")
    qr_url = models.TextField(blank=True, verbose_name="QR-ссылка СБП")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создана")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлена")

    class Meta:
        verbose_name = "Попытка оплаты"
        verbose_name_plural = "Попытки оплаты"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Payment({self.attempt_id}) {self.status} {self.amount} {self.currency}"
