"""
URL-маршруты приложения network.

Все эндпоинты доступны через /api/v1/ (настроено в корневом urls.py).
"""

from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from network.views import (
    CategoryViewSet,
    InventoryViewSet,
    NetworkNodeViewSet,
    OrderViewSet,
    OrganizationViewSet,
    ProductViewSet,
    ReturnRequestViewSet,
    RFQViewSet,
    StockMovementViewSet,
    SupplierCatalogViewSet,
)
from network.views.analytics import FranchiseSummaryView
from network.views.b2b import (
    B2BAccessView,
    B2BClientListView,
    B2BClientSetTierView,
    B2BMeTierHistoryView,
    OrgB2BMembersView,
    OrgB2BStatsView,
    OrgCancelInviteView,
    OrgInviteView,
    OrgRemoveMemberView,
    TierHistoryView,
)
from network.views.b2b_dashboard import B2BDashboardView, SupplierRecommendationView
from network.views.dashboard_summary import DashboardSummaryView
from network.views.demand_signals import DemandSignalsView
from network.views.franchise_forecast import ForecastView
from network.views.me import MeConsentView, MeLoginHistoryView, MeOrdersView, MeReturnsView, MeView
from network.views.org_members import OrgMembersView
from network.views.shop import (
    ShopCategoryListView,
    ShopCheckoutView,
    ShopMyOrdersView,
    ShopPayOrderView,
    ShopProductDetailView,
    ShopProductListView,
)
from network.views.task_health import TaskHealthView
from network.views.token_stats_health import TokenStatsView
from network.views.wishlist import WishlistItemViewSet, WishlistView

router = DefaultRouter()
router.register(r"network-nodes", NetworkNodeViewSet, basename="networknode")
router.register(r"categories", CategoryViewSet, basename="category")
router.register(r"products", ProductViewSet, basename="product")
router.register(r"orders", OrderViewSet, basename="order")
router.register(r"inventory", InventoryViewSet, basename="inventory")
router.register(r"stock-movements", StockMovementViewSet, basename="stockmovement")
router.register(r"return-requests", ReturnRequestViewSet, basename="returnrequest")
router.register(r"organizations", OrganizationViewSet, basename="organization")
router.register(r"wishlist/items", WishlistItemViewSet, basename="wishlistitem")
router.register(r"supplier-catalog", SupplierCatalogViewSet, basename="supplier-catalog")
router.register(r"rfq", RFQViewSet, basename="rfq")

urlpatterns: list = [
    path("", include(router.urls)),
    path("me/", MeView.as_view(), name="me"),
    path("me/orders/", MeOrdersView.as_view(), name="me-orders"),
    path("me/returns/", MeReturnsView.as_view(), name="me-returns"),
    path("me/consent/", MeConsentView.as_view(), name="me-consent"),
    path("me/login-history/", MeLoginHistoryView.as_view(), name="me-login-history"),
    path("wishlist/", WishlistView.as_view(), name="wishlist"),
    path("organizations/<int:org_id>/members/", OrgMembersView.as_view(), name="org-members"),
    # B2B корпоративный доступ
    path("b2b/me/access/", B2BAccessView.as_view(), name="b2b-me-access"),
    path("b2b/me/tier-history/", B2BMeTierHistoryView.as_view(), name="b2b-me-tier-history"),
    path("b2b/dashboard/", B2BDashboardView.as_view(), name="b2b-dashboard"),
    path("b2b/supplier-recommendation/", SupplierRecommendationView.as_view(), name="b2b-supplier-recommendation"),
    path("b2b/organizations/<int:org_id>/invite/", OrgInviteView.as_view(), name="b2b-org-invite"),
    path("b2b/organizations/<int:org_id>/members/", OrgB2BMembersView.as_view(), name="b2b-org-members"),
    path("b2b/organizations/<int:org_id>/members/<int:profile_id>/", OrgRemoveMemberView.as_view(), name="b2b-org-remove-member"),
    path("b2b/organizations/<int:org_id>/invites/<int:invite_id>/", OrgCancelInviteView.as_view(), name="b2b-org-cancel-invite"),
    path("b2b/organizations/<int:org_id>/stats/", OrgB2BStatsView.as_view(), name="b2b-org-stats"),
    path("b2b/clients/", B2BClientListView.as_view(), name="b2b-client-list"),
    path("b2b/clients/<int:org_id>/set-tier/", B2BClientSetTierView.as_view(), name="b2b-client-set-tier"),
    path("b2b/clients/<int:org_id>/tier-history/", TierHistoryView.as_view(), name="b2b-client-tier-history"),
    path("analytics/franchise-summary/", FranchiseSummaryView.as_view(), name="analytics-franchise-summary"),
    path("franchise/summary/", FranchiseSummaryView.as_view(), name="franchise-summary"),
    path("franchise/forecast/", ForecastView.as_view(), name="franchise-forecast"),
    path("analytics/demand-signals/", DemandSignalsView.as_view(), name="analytics-demand-signals"),
    path("analytics/dashboard-summary/", DashboardSummaryView.as_view(), name="analytics-dashboard-summary"),
    # Task-level Celery health (admin only)
    path("tasks/health/", TaskHealthView.as_view(), name="tasks-health"),
    # JWT token table row-count stats (admin only)
    path("health/token-stats/", TokenStatsView.as_view(), name="health-token-stats"),
    # AI Shop — публичный shopper-API (любой залогиненный пользователь)
    path("shop/categories/", ShopCategoryListView.as_view(), name="shop-categories"),
    path("shop/products/", ShopProductListView.as_view(), name="shop-products"),
    path("shop/products/<int:pk>/", ShopProductDetailView.as_view(), name="shop-product-detail"),
    path("shop/checkout/", ShopCheckoutView.as_view(), name="shop-checkout"),
    path("shop/orders/", ShopMyOrdersView.as_view(), name="shop-my-orders"),
    path("shop/orders/<int:pk>/pay/", ShopPayOrderView.as_view(), name="shop-pay-order"),
]
