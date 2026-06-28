"""
Команда: python manage.py mp_check_prices --marketplace wb --query "iPhone 15" [--limit 20]
         python manage.py mp_check_prices --marketplace all --query "iPhone 15" [--limit 20]

Снимает срез цен по поисковому запросу на выбранном маркетплейсе (или всех известных).
Мониторинг цен работает без seller-токена на маркетплейсах с открытым поиском.
"""

from django.core.management.base import BaseCommand

from marketplace_hub.clients.registry import MARKETPLACE_META, all_marketplace_ids
from marketplace_hub.price_monitor import check_prices

_VALID_IDS = [m["id"] for m in MARKETPLACE_META]


class Command(BaseCommand):
    help = "Снять срез цен по поисковому запросу на маркетплейсе."

    def add_arguments(self, parser):
        parser.add_argument(
            "--marketplace",
            required=True,
            choices=_VALID_IDS + ["all"],
            help="ID маркетплейса или 'all' для обхода всех: " + ", ".join(_VALID_IDS),
        )
        parser.add_argument(
            "--query",
            required=True,
            help="Поисковый запрос для мониторинга цен.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=20,
            help="Максимальное число результатов (по умолчанию 20).",
        )

    def handle(self, *args, **options):
        marketplace_id: str = options["marketplace"]
        query: str = options["query"]
        limit: int = max(1, min(options["limit"], 100))

        targets = all_marketplace_ids() if marketplace_id == "all" else [marketplace_id]

        for mid in targets:
            self.stdout.write(
                f"Мониторинг цен: {mid!r} / {query!r} (limit={limit})…"
            )
            snapshots = check_prices(mid, query=query, limit=limit)

            if not snapshots:
                self.stdout.write(
                    self.style.WARNING(
                        f"[{mid}] Маркетплейс не настроен или результатов нет."
                    )
                )
            else:
                self.stdout.write(
                    self.style.SUCCESS(f"[{mid}] Получено {len(snapshots)} снимков цен.")
                )
                for snap in snapshots[:5]:
                    self.stdout.write(
                        f"  {snap.name[:50]} — {snap.price} руб. (SKU: {snap.sku})"
                    )
