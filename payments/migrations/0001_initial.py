import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="PaymentAttempt",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "attempt_id",
                    models.UUIDField(
                        db_index=True,
                        unique=True,
                        verbose_name="ID попытки (UUID)",
                    ),
                ),
                (
                    "order_id",
                    models.IntegerField(
                        blank=True,
                        db_index=True,
                        null=True,
                        verbose_name="ID заказа (Order.pk)",
                    ),
                ),
                (
                    "provider",
                    models.CharField(
                        default="sbp_mock",
                        max_length=32,
                        verbose_name="Провайдер",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PENDING", "Ожидает оплаты"),
                            ("COMPLETED", "Оплачено (тест)"),
                            ("FAILED", "Ошибка"),
                        ],
                        db_index=True,
                        default="PENDING",
                        max_length=16,
                        verbose_name="Статус",
                    ),
                ),
                (
                    "amount",
                    models.DecimalField(
                        decimal_places=2,
                        default=0,
                        max_digits=12,
                        verbose_name="Сумма",
                    ),
                ),
                (
                    "currency",
                    models.CharField(
                        default="RUB",
                        max_length=3,
                        verbose_name="Валюта",
                    ),
                ),
                (
                    "test_mode",
                    models.BooleanField(
                        default=True,
                        verbose_name="Тестовый режим",
                    ),
                ),
                (
                    "qr_url",
                    models.TextField(blank=True, verbose_name="QR-ссылка СБП"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="Создана"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="Обновлена"),
                ),
            ],
            options={
                "verbose_name": "Попытка оплаты",
                "verbose_name_plural": "Попытки оплаты",
                "ordering": ["-created_at"],
            },
        ),
    ]
