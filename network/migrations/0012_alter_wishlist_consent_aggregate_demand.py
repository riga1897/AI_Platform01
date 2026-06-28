"""Change default of consent_aggregate_demand from True to False (152-ФЗ compliance)."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0011_demand_signals"),
    ]

    operations = [
        migrations.AlterField(
            model_name="wishlist",
            name="consent_aggregate_demand",
            field=models.BooleanField(
                default=False,
                verbose_name="Согласие на агрегаты спроса",
                help_text=(
                    "Согласие пользователя на участие его вишлиста в обезличенной "
                    "сетевой аналитике спроса. Пользователь может отключить через API."
                ),
            ),
        ),
    ]
