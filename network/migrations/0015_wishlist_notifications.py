"""Add notify_wishlist_available to UserProfile and last_notified_at to WishlistItem."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0014_merge_20260505_1849"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql=(
                        "ALTER TABLE network_userprofile "
                        "ADD COLUMN IF NOT EXISTS notify_wishlist_available boolean NOT NULL DEFAULT true;"
                    ),
                    reverse_sql=(
                        "ALTER TABLE network_userprofile "
                        "DROP COLUMN IF EXISTS notify_wishlist_available;"
                    ),
                ),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="userprofile",
                    name="notify_wishlist_available",
                    field=models.BooleanField(
                        default=True,
                        verbose_name="Уведомлять о появлении товаров из вишлиста",
                        help_text=(
                            "Если True — пользователь получает email, когда товар из вишлиста "
                            "снова появляется в наличии."
                        ),
                    ),
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql=(
                        "ALTER TABLE network_wishlistitem "
                        "ADD COLUMN IF NOT EXISTS last_notified_at timestamptz NULL;"
                    ),
                    reverse_sql=(
                        "ALTER TABLE network_wishlistitem "
                        "DROP COLUMN IF EXISTS last_notified_at;"
                    ),
                ),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="wishlistitem",
                    name="last_notified_at",
                    field=models.DateTimeField(
                        null=True,
                        blank=True,
                        verbose_name="Последнее уведомление о наличии",
                        help_text=(
                            "Дата последней отправки email-уведомления о появлении товара в наличии. "
                            "Используется для дедупликации: повторное уведомление не раньше 24 часов."
                        ),
                    ),
                ),
            ],
        ),
    ]
