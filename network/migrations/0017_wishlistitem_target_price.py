"""Add target_price and price_notified_at to WishlistItem."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0016_price_tier_change_log"),
    ]

    operations = [
        migrations.AddField(
            model_name="wishlistitem",
            name="target_price",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                help_text=(
                    "Желаемая цена покупки. Когда текущая цена упадёт до этого значения "
                    "или ниже, пользователь получит email-уведомление."
                ),
                max_digits=12,
                null=True,
                verbose_name="Целевая цена",
            ),
        ),
        migrations.AddField(
            model_name="wishlistitem",
            name="price_notified_at",
            field=models.DateTimeField(
                blank=True,
                help_text=(
                    "Дата последней отправки email-уведомления о достижении целевой цены. "
                    "Повторное уведомление отправляется не раньше чем через 7 дней."
                ),
                null=True,
                verbose_name="Уведомлено о целевой цене",
            ),
        ),
    ]
