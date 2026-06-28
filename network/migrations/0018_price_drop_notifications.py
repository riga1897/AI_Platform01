"""Add notify_wishlist_price_drop to UserProfile and price_drop_notified_at to WishlistItem."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0017_wishlistitem_target_price"),
    ]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="notify_wishlist_price_drop",
            field=models.BooleanField(
                default=True,
                help_text=(
                    "Если True — пользователь получает email, когда цена на товар из вишлиста "
                    "снижается на заданный процент (PRICE_DROP_THRESHOLD_PCT, по умолчанию 10%)."
                ),
                verbose_name="Уведомлять о снижении цены на товары из вишлиста",
            ),
        ),
        migrations.AddField(
            model_name="wishlistitem",
            name="price_drop_notified_at",
            field=models.DateTimeField(
                blank=True,
                help_text=(
                    "Дата последней отправки email-уведомления о значительном снижении цены "
                    "(на PRICE_DROP_THRESHOLD_PCT% и более). Повторное уведомление — не раньше 24 часов."
                ),
                null=True,
                verbose_name="Последнее уведомление о снижении цены",
            ),
        ),
    ]
