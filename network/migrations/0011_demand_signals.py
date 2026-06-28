"""Add product FK to WishlistItem and consent flag to Wishlist for demand signals."""

from __future__ import annotations

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0010_alter_wishlistitem_options_alter_rfq_id_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="wishlist",
            name="consent_aggregate_demand",
            field=models.BooleanField(
                default=True,
                help_text=(
                    "Согласие пользователя на участие его вишлиста в обезличенной "
                    "сетевой аналитике спроса. Пользователь может отключить через API."
                ),
                verbose_name="Согласие на агрегаты спроса",
            ),
        ),
        migrations.AddField(
            model_name="wishlistitem",
            name="product",
            field=models.ForeignKey(
                blank=True,
                db_index=True,
                help_text=(
                    "Опциональная привязка к товару каталога. Заполняется автоматически, "
                    "если позиция добавлена из AI Shop. Свободный ввод по строке оставляет NULL."
                ),
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="wishlist_items",
                to="network.product",
                verbose_name="Товар каталога",
            ),
        ),
    ]
