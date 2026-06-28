"""
Management-команда generate_demo_history.

Создаёт ≥15 StockMovement (OUT) записей за последние 60 дней
для не менее 3 узлов сети и 5 товаров — демо-данные для прогноза спроса.
"""
from __future__ import annotations

import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone


class Command(BaseCommand):
    help = "Generates demo StockMovement (sales) history for franchise demand forecasting"

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing OUT StockMovements before generating new ones",
        )

    def handle(self, *args, **options) -> None:
        from network.models import Inventory, NetworkNode, Product, StockMovement

        if options["reset"]:
            deleted, _ = StockMovement.objects.filter(
                movement_type=StockMovement.MovementType.OUT,
                note__contains="generate_demo_history",
            ).delete()
            self.stdout.write(f"Deleted {deleted} existing demo OUT movements.")

        nodes = list(NetworkNode.objects.order_by("hierarchy_level", "name")[:6])
        products = list(Product.objects.order_by("id")[:6])

        if not nodes:
            self.stdout.write(
                self.style.ERROR("No NetworkNode objects found. Run load_demo_data first.")
            )
            return
        if not products:
            self.stdout.write(
                self.style.ERROR("No Product objects found. Run load_demo_data first.")
            )
            return

        if len(nodes) < 3:
            self.stdout.write(
                self.style.ERROR(
                    f"Need at least 3 NetworkNodes, found {len(nodes)}. Run load_demo_data first."
                )
            )
            return
        if len(products) < 5:
            self.stdout.write(
                self.style.ERROR(
                    f"Need at least 5 Products, found {len(products)}. Run load_demo_data first."
                )
            )
            return

        target_nodes = nodes[:6]
        target_products = products[:5]

        now = timezone.now()
        created_count = 0

        for node in target_nodes:
            for product in target_products:
                inventory, _ = Inventory.objects.get_or_create(
                    node=node,
                    product=product,
                    defaults={"quantity": 200, "min_stock_level": 5},
                )

                num_records = random.randint(5, 8)
                for _ in range(num_records):
                    days_ago = random.randint(1, 60)
                    ts = now - timedelta(days=days_ago, hours=random.randint(0, 23))
                    qty = random.randint(1, 12)
                    sm = StockMovement(
                        inventory=inventory,
                        movement_type=StockMovement.MovementType.OUT,
                        quantity=-qty,
                        note="Демо-продажа (generate_demo_history)",
                    )
                    sm.save()
                    StockMovement.objects.filter(pk=sm.pk).update(created_at=ts)
                    created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Created {created_count} StockMovement (OUT) records "
                f"for {len(target_nodes)} nodes × {len(target_products)} products "
                f"(≥15 total, spread over 60 days)."
            )
        )
