"""Представления API приложения network.

Модуль экспортирует viewset'ы доменных ресурсов и отдельный API Root,
который служит понятной стартовой точкой для MVP-демонстрации.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer, TemplateHTMLRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.reverse import reverse
from rest_framework.views import APIView

from network.views.catalog import CategoryViewSet, ProductViewSet
from network.views.network import NetworkNodeViewSet
from network.views.orders import OrderViewSet, ReturnRequestViewSet
from network.views.organization import OrganizationViewSet
from network.views.rfq import RFQViewSet, SupplierCatalogViewSet
from network.views.warehouse import InventoryViewSet, StockMovementViewSet

__all__ = [
    "ApiRootView",
    "api_root_view",
    "NetworkNodeViewSet",
    "CategoryViewSet",
    "ProductViewSet",
    "OrderViewSet",
    "InventoryViewSet",
    "StockMovementViewSet",
    "ReturnRequestViewSet",
    "OrganizationViewSet",
    "SupplierCatalogViewSet",
    "RFQViewSet",
]


class ApiRootView(APIView):
    """Корневой эндпоинт API.

    GET возвращает карту API для MVP: продуктовые демо-эндпоинты, AI-слой,
    документацию, healthcheck и legacy-ресурсы, оставленные для совместимости.
    Авторизация выполняется через JWT: POST /auth/login/ -> Bearer access_token.
    """

    permission_classes = [AllowAny]
    renderer_classes = [TemplateHTMLRenderer, JSONRenderer]
    template_name = "api/root.html"

    @extend_schema(
        summary="Корень API",
        description=(
            "Возвращает карту API для MVP-демонстрации Retail AI: продукты, "
            "демо-эндпоинты, AI-слой, документацию и legacy-ресурсы."
        ),
        request=None,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Каталог API-ресурсов."),
        },
    )
    def get(self, request: Request, format: str | None = None) -> Response:  # noqa: A002
        def uri(path: str) -> str:
            return path

        def item(label: str, path: str, description: str = "", method: str = "GET") -> dict[str, str]:
            return {
                "label": label,
                "path": uri(path),
                "method": method,
                "description": description,
            }

        products: dict[str, Any] = {
            "payguard": {
                "title": "PayGuard",
                "purpose": "Контроль закупочных отклонений и рекомендаций до оплаты.",
                "demo_api": uri("/api/v1/ai/mvp/payguard/"),
                "frontend": uri("/payguard"),
            },
            "cross_reference": {
                "title": "AI-инженер аналогов",
                "purpose": "Подбор технических аналогов, проверка datasheet и подготовка рекомендаций.",
                "demo_api": uri("/api/v1/ai/mvp/cross-reference/"),
                "frontend": uri("/cross-reference"),
            },
            "profitguard": {
                "title": "ProfitGuard: контроль прибыли",
                "purpose": "Поиск утечек прибыли и формирование пакета действий.",
                "demo_api": uri("/api/v1/ai/mvp/profitguard/"),
                "frontend": uri("/profitguard"),
            },
        }

        groups: list[dict[str, Any]] = [
            {
                "title": "MVP-продукты",
                "description": "Основные демо-эндпоинты и экраны первого слоя.",
                "items": [
                    item("PayGuard API", "/api/v1/ai/mvp/payguard/", "Сводка рекомендаций по закупочному документу."),
                    item("PayGuard UI", "/payguard", "Рабочий экран продукта."),
                    item(
                        "AI-инженер аналогов API",
                        "/api/v1/ai/mvp/cross-reference/",
                        "Подбор и консолидация рекомендаций по аналогам.",
                    ),
                    item("AI-инженер аналогов UI", "/cross-reference", "Рабочий экран продукта."),
                    item("ProfitGuard API", "/api/v1/ai/mvp/profitguard/", "Контроль утечек прибыли."),
                    item("ProfitGuard UI", "/profitguard", "Рабочий экран продукта."),
                ],
            },
            {
                "title": "AI-слой",
                "description": "Ассистент, история, agent pipeline и технический статус провайдеров.",
                "items": [
                    item("AI ping", "/api/v1/ai/ping/", "Проверка доступности AI-модуля."),
                    item("AI status", "/api/v1/ai/status/", "Статус AI-взаимодействий."),
                    item("AI history", "/api/v1/ai/history/", "История AI-запусков."),
                    item("Provider status", "/api/v1/ai/provider-status/", "Статус LLM-провайдера."),
                    item("AI chat", "/api/v1/ai/chat/", "Чат ассистента.", "POST"),
                    item("AI chat feedback", "/api/v1/ai/chat/feedback/", "Обратная связь по ответу.", "POST"),
                    item("AI sessions", "/api/v1/ai/sessions/", "Сессии ассистента."),
                    item("Agent runs", "/api/v1/ai/agent/", "История запусков agent pipeline."),
                    item("Run agent", "/api/v1/ai/agent/run/", "Запуск pipeline.", "POST"),
                    item("AI Pipeline UI", "/ai-pipeline", "Архитектурный контур AI Pipeline + Security Agent."),
                ],
            },
            {
                "title": "RAG и системные инструкции",
                "description": "Технический задел backend. В пользовательский MVP-сценарий RAG пока не входит.",
                "items": [
                    item("RAG config", "/api/v1/ai/rag/config/", "Конфигурация RAG."),
                    item("RAG documents", "/api/v1/ai/rag/documents/", "Документы базы знаний."),
                    item("RAG search", "/api/v1/ai/rag/search/", "Поиск по индексированным фрагментам.", "POST"),
                    item("RAG ask", "/api/v1/ai/rag/ask/", "Вопрос к RAG-контексту.", "POST"),
                    item("System instructions", "/api/v1/ai/system-instructions/", "Системные инструкции."),
                ],
            },
            {
                "title": "Пользователь и профиль",
                "description": "Профиль, согласия, история входов и персональные данные текущего пользователя.",
                "items": [
                    item("Me", "/api/v1/me/", "Текущий пользователь."),
                    item("Consent", "/api/v1/me/consent/", "Принятие или отзыв согласия.", "PATCH"),
                    item("Login history", "/api/v1/me/login-history/", "История входов."),
                    item("My orders", "/api/v1/me/orders/", "Заказы пользователя."),
                    item("My returns", "/api/v1/me/returns/", "Возвраты пользователя."),
                    item("Wishlist", "/api/v1/wishlist/", "Избранное."),
                    item("Wishlist items", "/api/v1/wishlist/items/", "Позиции избранного."),
                    item("Profile UI", "/profile", "Экран профиля."),
                ],
            },
            {
                "title": "Авторизация",
                "description": "JWT, регистрация, выход, сброс пароля и 2FA.",
                "items": [
                    item("Login", "/auth/login/", "Получение JWT-токена.", "POST"),
                    item("Logout", "/auth/logout/", "Выход с отзывом refresh-токена.", "POST"),
                    item("Registration", "/auth/registration/", "Регистрация.", "POST"),
                    item("Token refresh", "/auth/token/refresh/", "Обновление access token.", "POST"),
                    item("Password reset", "/auth/password/reset/", "Запрос сброса пароля.", "POST"),
                    item("Password change", "/auth/password/change/", "Смена пароля.", "POST"),
                    item("2FA setup", "/auth/2fa/setup/", "Настройка TOTP."),
                    item("2FA verify", "/auth/2fa/verify/", "Проверка TOTP.", "POST"),
                    item("2FA disable", "/auth/2fa/disable/", "Отключение TOTP.", "POST"),
                    item("DRF session auth", "/api-auth/", "Вход для browsable API."),
                ],
            },
            {
                "title": "Legacy shop",
                "description": "B2C-контур оставлен для совместимости и демонстрационных данных.",
                "items": [
                    item("Shop categories", "/api/v1/shop/categories/"),
                    item("Shop products", "/api/v1/shop/products/"),
                    item("Shop checkout", "/api/v1/shop/checkout/", method="POST"),
                    item("Shop orders", "/api/v1/shop/orders/"),
                    item("Shop product API", "/api/v1/products/"),
                    item("Categories API", "/api/v1/categories/"),
                    item("Orders API", "/api/v1/orders/"),
                    item("Return requests", "/api/v1/return-requests/"),
                    item("Catalog UI", "/shop"),
                    item("Cart UI", "/shop/cart"),
                    item("Orders UI", "/shop/orders"),
                ],
            },
            {
                "title": "Legacy B2B",
                "description": "B2B-закупки, RFQ, поставщики и организации.",
                "items": [
                    item("B2B dashboard", "/api/v1/b2b/dashboard/"),
                    item("B2B access", "/api/v1/b2b/me/access/"),
                    item("B2B clients", "/api/v1/b2b/clients/"),
                    item("Organizations", "/api/v1/organizations/"),
                    item("Supplier catalog", "/api/v1/supplier-catalog/"),
                    item("RFQ", "/api/v1/rfq/"),
                    item("Supplier recommendation", "/api/v1/b2b/supplier-recommendation/", method="POST"),
                    item("B2B UI", "/b2b"),
                    item("B2B catalog UI", "/b2b/catalog"),
                    item("RFQ UI", "/b2b/rfq"),
                ],
            },
            {
                "title": "Legacy ops",
                "description": "Операционный контур: сеть, склад, аналитика, франшиза и спрос.",
                "items": [
                    item("Network nodes", "/api/v1/network-nodes/"),
                    item("Inventory", "/api/v1/inventory/"),
                    item("Stock movements", "/api/v1/stock-movements/"),
                    item("Dashboard summary", "/api/v1/analytics/dashboard-summary/"),
                    item("Demand signals", "/api/v1/analytics/demand-signals/"),
                    item("Franchise summary", "/api/v1/franchise/summary/"),
                    item("Franchise forecast", "/api/v1/franchise/forecast/", method="POST"),
                    item("Task health", "/api/v1/tasks/health/"),
                    item("Token stats", "/api/v1/health/token-stats/"),
                    item("Ops UI", "/ops/dashboard"),
                ],
            },
            {
                "title": "Интеграции и обмен",
                "description": "Marketplace, платежи и импорт/экспорт.",
                "items": [
                    item("Marketplace configured", "/api/v1/marketplace/configured/"),
                    item("Marketplace status", "/api/v1/marketplace/status/"),
                    item("Marketplace import", "/api/v1/marketplace/import/", method="POST"),
                    item("Marketplace check prices", "/api/v1/marketplace/check-prices/", method="POST"),
                    item("Marketplace sync logs", "/api/v1/marketplace/sync-logs/"),
                    item("Marketplace price snapshots", "/api/v1/marketplace/price-snapshots/"),
                    item("SBP init", "/api/v1/payments/sbp/init/", method="POST"),
                    item("Data import", "/api/v1/data-sync/import/", method="POST"),
                    item("Data export", "/api/v1/data-sync/export/", method="POST"),
                ],
            },
            {
                "title": "Документация и состояние",
                "description": "OpenAPI и системные проверки.",
                "items": [
                    item("Swagger UI", "/api/docs/"),
                    item("ReDoc", "/api/redoc/"),
                    item("OpenAPI schema", "/api/schema/"),
                    item("Healthz", "/healthz/"),
                    item("Readyz", "/readyz/"),
                    item("Worker healthz", "/worker-healthz/"),
                    item("Admin", "/admin/"),
                ],
            },
        ]

        data_response: dict[str, Any] = {
            "name": "Retail AI API",
            "version": "v1",
            "status": "MVP",
            "description": (
                "Единый backend API для трёх прикладных AI-продуктов: "
                "PayGuard, AI-инженер аналогов и ProfitGuard."
            ),
            "auth": {
                "login": uri("/auth/login/"),
                "registration": uri("/auth/registration/"),
                "token_refresh": uri("/auth/token/refresh/"),
                "logout": uri("/auth/logout/"),
                "password_reset": uri("/auth/password/reset/"),
            },
            "products": products,
            "api_groups": groups,
            "ai_layer": {
                "assistant_chat": uri("/api/v1/ai/chat/"),
                "agent_run": uri("/api/v1/ai/agent/run/"),
                "agent_history": uri("/api/v1/ai/agent/"),
                "provider_status": uri("/api/v1/ai/provider-status/"),
                "pipeline_frontend": uri("/ai-pipeline"),
            },
            "docs": {
                "swagger": uri("/api/docs/"),
                "redoc": uri("/api/redoc/"),
                "schema": uri("/api/schema/"),
            },
            "health": {
                "app": uri("/healthz/"),
                "readiness": uri("/readyz/"),
                "worker": uri("/worker-healthz/"),
            },
            "mvp_boundaries": {
                "document_upload": "Не входит в MVP. Документы показаны как демо-данные.",
                "rag": "Запланирован как следующий слой; в MVP не является пользовательским сценарием.",
                "external_actions": "Реальные оплаты, RFQ-отправки и интеграции не выполняются.",
            },
        }

        if request.user and request.user.is_authenticated:
            data_response["legacy_resources"] = {
                "network_nodes": reverse("networknode-list", request=None, format=format),
                "products": reverse("product-list", request=None, format=format),
                "categories": reverse("category-list", request=None, format=format),
                "orders": reverse("order-list", request=None, format=format),
                "inventory": reverse("inventory-list", request=None, format=format),
                "stock_movements": reverse("stockmovement-list", request=None, format=format),
                "return_requests": reverse("returnrequest-list", request=None, format=format),
            }
        else:
            data_response["подсказка"] = (
                "Отправьте POST /auth/login/ с {email, password}, чтобы получить JWT-токен. "
                "Затем добавьте заголовок Authorization: Bearer <access_token>."
            )

        return Response(data_response, template_name=self.template_name)


api_root_view = ApiRootView.as_view()
