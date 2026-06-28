"""Merge migration: 0012_alter_order_status + 0012_alter_wishlist_consent_aggregate_demand."""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0012_alter_order_status"),
        ("network", "0012_alter_wishlist_consent_aggregate_demand"),
    ]

    operations = []
