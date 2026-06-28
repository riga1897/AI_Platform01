"""Add consent_aggregate_demand_set field to Wishlist model."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0012_merge_order_status_and_wishlist_consent"),
    ]

    operations = [
        migrations.AddField(
            model_name="wishlist",
            name="consent_aggregate_demand_set",
            field=models.BooleanField(
                default=False,
                verbose_name="Выбор по агрегатам сделан",
                help_text=(
                    "True, если пользователь явно сделал выбор (opt-in или opt-out) "
                    "по участию в обезличенной аналитике спроса. False означает, что "
                    "экран выбора ещё не был показан или пользователь не ответил."
                ),
            ),
        ),
    ]
