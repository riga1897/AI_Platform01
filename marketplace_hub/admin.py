from django.contrib import admin
from django.contrib import messages

from marketplace_hub.models import MarketplacePriceSnapshot, MarketplaceSyncLog
from marketplace_hub.price_monitor import check_prices


@admin.register(MarketplaceSyncLog)
class MarketplaceSyncLogAdmin(admin.ModelAdmin):
    list_display = ["marketplace", "status", "imported_count", "error_count", "created_at"]
    list_filter = ["marketplace", "status"]
    readonly_fields = [
        "marketplace",
        "status",
        "imported_count",
        "error_count",
        "message",
        "created_at",
    ]
    ordering = ["-created_at"]


@admin.register(MarketplacePriceSnapshot)
class MarketplacePriceSnapshotAdmin(admin.ModelAdmin):
    list_display = ["marketplace", "sku", "name", "price", "query", "timestamp"]
    list_filter = ["marketplace"]
    search_fields = ["sku", "name", "query"]
    readonly_fields = [
        "marketplace",
        "sku",
        "name",
        "brand",
        "query",
        "price",
        "price_original",
        "rating",
        "reviews_count",
        "url",
        "timestamp",
    ]
    ordering = ["-timestamp"]
    actions = ["recheck_prices"]

    @admin.action(description="Повторить мониторинг цен по выбранным снимкам")
    def recheck_prices(self, request, queryset):
        done: set[tuple[str, str]] = set()
        total_new = 0
        for snap in queryset:
            key = (snap.marketplace, snap.query)
            if key in done:
                continue
            done.add(key)
            new_snaps = check_prices(snap.marketplace, query=snap.query)
            total_new += len(new_snaps)

        pairs = len(done)
        self.message_user(
            request,
            f"Мониторинг выполнен по {pairs} паре(ам) маркетплейс/запрос. "
            f"Сохранено {total_new} новых снимков цен.",
            messages.SUCCESS,
        )
