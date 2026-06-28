"""
Команда: python manage.py mp_import_products --marketplace wb [--limit 100]
         python manage.py mp_import_products --marketplace all [--limit 100]

Импортирует товары из выбранного маркетплейса (или всех настроенных) в Product-каталог.
"""

from django.core.management.base import BaseCommand, CommandError

from marketplace_hub.clients.registry import MARKETPLACE_META, configured_marketplace_ids
from marketplace_hub.importer import import_products

_VALID_IDS = [m["id"] for m in MARKETPLACE_META]


class Command(BaseCommand):
    help = "Импортировать товары из маркетплейса в базу данных."

    def add_arguments(self, parser):
        parser.add_argument(
            "--marketplace",
            required=True,
            choices=_VALID_IDS + ["all"],
            help="ID маркетплейса или 'all' для обхода всех настроенных: " + ", ".join(_VALID_IDS),
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=100,
            help="Максимальное число карточек для импорта (по умолчанию 100).",
        )

    def handle(self, *args, **options):
        marketplace_id: str = options["marketplace"]
        limit: int = max(1, min(options["limit"], 500))

        if marketplace_id == "all":
            targets = configured_marketplace_ids()
            if not targets:
                self.stdout.write(self.style.WARNING("Нет настроенных маркетплейсов."))
                return
        else:
            targets = [marketplace_id]

        for mid in targets:
            self.stdout.write(f"Импорт из {mid!r} (limit={limit})…")
            log = import_products(mid, limit=limit)

            if log.status == "success":
                self.stdout.write(
                    self.style.SUCCESS(
                        f"[{mid}] Готово: импортировано {log.imported_count} товаров."
                    )
                )
            elif log.status == "partial":
                self.stdout.write(
                    self.style.WARNING(
                        f"[{mid}] Частично: {log.imported_count} импортировано, "
                        f"{log.error_count} ошибок. {log.message}"
                    )
                )
            else:
                if marketplace_id == "all":
                    self.stdout.write(
                        self.style.ERROR(f"[{mid}] Ошибка: {log.message}")
                    )
                else:
                    raise CommandError(f"Импорт завершился ошибкой: {log.message}")
