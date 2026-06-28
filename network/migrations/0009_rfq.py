"""
Migration: stub for 0009_rfq.

The RFQ and RFQItem tables were created by 0008_add_rfq (which uses the full
DRAFT/SUBMITTED/ACCEPTED/REJECTED/CANCELLED state machine and product FK).
This migration is a no-op that simply declares a dependency on the merge
migration so the downstream 0010 migration can be applied.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0009_merge_b2b"),
    ]

    operations = []
