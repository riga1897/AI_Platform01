from django.db import migrations


class Migration(migrations.Migration):
    """Merge migration: resolves the two 0008 leaf nodes (0008_add_rfq and 0008_b2b_invite)."""

    dependencies = [
        ("network", "0008_add_rfq"),
        ("network", "0008_b2b_invite"),
    ]

    operations = []
