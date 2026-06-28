"""Migration: add Organization.is_active and OrganizationInvite model."""

from __future__ import annotations

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0007_add_wishlist"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="organization",
            name="is_active",
            field=models.BooleanField(
                default=True,
                help_text="Неактивные организации не получают корпоративный доступ к AI Shop.",
                verbose_name="Активна",
            ),
        ),
        migrations.CreateModel(
            name="OrganizationInvite",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Время создания")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Время обновления")),
                ("email", models.EmailField(verbose_name="Email приглашённого")),
                ("accepted", models.BooleanField(default=False, verbose_name="Принято")),
                ("accepted_at", models.DateTimeField(blank=True, null=True, verbose_name="Дата принятия")),
                (
                    "organization",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="invites",
                        to="network.organization",
                        verbose_name="Организация",
                    ),
                ),
                (
                    "invited_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="sent_invites",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Кто пригласил",
                    ),
                ),
            ],
            options={
                "verbose_name": "Приглашение в организацию",
                "verbose_name_plural": "Приглашения в организацию",
                "ordering": ["-created_at"],
            },
        ),
        migrations.AlterUniqueTogether(
            name="organizationinvite",
            unique_together={("organization", "email")},
        ),
    ]
