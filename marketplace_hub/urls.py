"""URL-маршруты приложения marketplace_hub."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from marketplace_hub.views import (
    MarketplaceCheckPricesView,
    MarketplaceConfiguredView,
    MarketplaceImportView,
    MarketplacePriceSnapshotViewSet,
    MarketplaceStatusView,
    MarketplaceSyncLogViewSet,
)

router = SimpleRouter()
router.register(
    r"marketplace/sync-logs",
    MarketplaceSyncLogViewSet,
    basename="marketplace-sync-log",
)
router.register(
    r"marketplace/price-snapshots",
    MarketplacePriceSnapshotViewSet,
    basename="marketplace-price-snapshot",
)

urlpatterns = [
    path(
        "marketplace/configured/",
        MarketplaceConfiguredView.as_view(),
        name="marketplace-configured",
    ),
    path(
        "marketplace/status/",
        MarketplaceStatusView.as_view(),
        name="marketplace-status",
    ),
    path(
        "marketplace/import/",
        MarketplaceImportView.as_view(),
        name="marketplace-import",
    ),
    path(
        "marketplace/check-prices/",
        MarketplaceCheckPricesView.as_view(),
        name="marketplace-check-prices",
    ),
    path("", include(router.urls)),
]
