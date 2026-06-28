from __future__ import annotations

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0015_wishlist_notifications"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PriceTierChangeLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "old_tier",
                    models.CharField(
                        choices=[
                            ("RETAIL", "Розничный"),
                            ("BRONZE", "Бронза (−5%)"),
                            ("SILVER", "Серебро (−10%)"),
                            ("GOLD", "Золото (−15%)"),
                        ],
                        max_length=10,
                        verbose_name="Предыдущий тир",
                    ),
                ),
                (
                    "new_tier",
                    models.CharField(
                        choices=[
                            ("RETAIL", "Розничный"),
                            ("BRONZE", "Бронза (−5%)"),
                            ("SILVER", "Серебро (−10%)"),
                            ("GOLD", "Золото (−15%)"),
                        ],
                        max_length=10,
                        verbose_name="Новый тир",
                    ),
                ),
                (
                    "changed_at",
                    models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="Время изменения"),
                ),
                (
                    "changed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="tier_changes_made",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Кто изменил",
                    ),
                ),
                (
                    "organization",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="tier_change_logs",
                        to="network.organization",
                        verbose_name="Организация",
                    ),
                ),
            ],
            options={
                "verbose_name": "История изменения тира",
                "verbose_name_plural": "История изменений тира",
                "ordering": ["-changed_at"],
            },
        ),
    ]
