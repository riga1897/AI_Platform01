from __future__ import annotations

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("ai_assistant", "0007_chatsession_product_id"),
        ("network", "0001_initial"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="chatsession",
            name="product_id",
        ),
        migrations.AddField(
            model_name="chatsession",
            name="product",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="chat_sessions",
                to="network.product",
                verbose_name="Товар (контекст карточки)",
                help_text=(
                    "Товар, открытый пользователем при создании сессии. "
                    "Используется при возобновлении, если клиент не прислал product_id."
                ),
            ),
        ),
    ]
