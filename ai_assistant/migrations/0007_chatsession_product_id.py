from __future__ import annotations

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("ai_assistant", "0006_chatmessage_was_complex_chatmessagefeedback_classifierkeyword"),
    ]

    operations = [
        migrations.AddField(
            model_name="chatsession",
            name="product_id",
            field=models.IntegerField(
                blank=True,
                null=True,
                db_index=True,
                verbose_name="ID товара (контекст карточки товара)",
                help_text=(
                    "Если сессия открыта со страницы карточки товара, здесь хранится его ID. "
                    "При возобновлении сессии используется для восстановления контекста товара, "
                    "даже если фронтенд не передаёт product_id повторно."
                ),
            ),
        ),
    ]
