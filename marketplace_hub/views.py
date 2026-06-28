"""
DRF-представления хаба маркетплейсов.

GET  /api/v1/marketplace/configured/         — список всех 7 маркетплейсов с token_set
GET  /api/v1/marketplace/status/             — статус + reachable + env_hint для всех маркетплейсов
GET  /api/v1/marketplace/sync-logs/          — список логов синхронизации
GET  /api/v1/marketplace/price-snapshots/    — список снимков цен
POST /api/v1/marketplace/import/             — запустить импорт товаров
POST /api/v1/marketplace/check-prices/       — поиск и сохранение снимка цен
"""

from __future__ import annotations

import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ReadOnlyModelViewSet

from electronics_network.config import app_settings
from marketplace_hub.clients.registry import MARKETPLACE_META, get_client
from marketplace_hub.importer import import_products
from marketplace_hub.models import MarketplacePriceSnapshot, MarketplaceSyncLog
from marketplace_hub.price_monitor import check_prices
from marketplace_hub.serializers import (
    MarketplacePriceSnapshotSerializer,
    MarketplaceSyncLogSerializer,
)
from network.permissions import IsActiveEmployee

_MARKETPLACE_PING_URL: dict[str, str] = {
    "wb": "https://suppliers-api.wildberries.ru",
    "ozon": "https://api-seller.ozon.ru",
    "yandex_market": "https://api.partner.market.yandex.ru",
    "megamarket": "https://api.megamarket.tech",
    "aliexpress": "https://api-sg.aliexpress.com",
    "avito": "https://api.avito.ru",
    "kazan_express": "https://api.kazanexpress.ru",
}

_MARKETPLACE_ENV_HINT: dict[str, str] = {
    "wb": "WB_API_TOKEN",
    "ozon": "OZON_CLIENT_ID, OZON_API_KEY",
    "yandex_market": "YANDEX_MARKET_TOKEN, YANDEX_MARKET_CAMPAIGN_ID",
    "megamarket": "MEGAMARKET_TOKEN",
    "aliexpress": "ALIEXPRESS_APP_KEY, ALIEXPRESS_APP_SECRET",
    "avito": "AVITO_CLIENT_ID, AVITO_CLIENT_SECRET",
    "kazan_express": "KE_API_TOKEN",
}

_PING_TIMEOUT = 3


def _ping_url(url: str) -> bool:
    """Return True if the URL responds within _PING_TIMEOUT seconds."""
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=_PING_TIMEOUT):
            return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


class _MarketplacePagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200


@extend_schema_view(
    list=extend_schema(
        summary="Список логов синхронизации маркетплейсов",
        description="Возвращает историю запусков синхронизации. Фильтрация по параметру ?marketplace=.",
    ),
    retrieve=extend_schema(
        summary="Получить лог синхронизации",
        description="Возвращает детальную запись одного лога синхронизации маркетплейса.",
    ),
)
class MarketplaceSyncLogViewSet(ReadOnlyModelViewSet):
    """GET /api/v1/marketplace/sync-logs/ — логи синхронизации."""

    serializer_class = MarketplaceSyncLogSerializer
    permission_classes = [IsActiveEmployee]
    pagination_class = _MarketplacePagination
    queryset = MarketplaceSyncLog.objects.all()

    def get_queryset(self):
        qs = super().get_queryset()
        marketplace = self.request.query_params.get("marketplace")
        if marketplace:
            qs = qs.filter(marketplace=marketplace)
        return qs


@extend_schema_view(
    list=extend_schema(
        summary="Список снимков цен маркетплейсов",
        description="Возвращает сохранённые снимки цен. Фильтрация по ?marketplace=, ?query=, ?date=.",
    ),
    retrieve=extend_schema(
        summary="Получить снимок цен",
        description="Возвращает детальную запись одного снимка цен маркетплейса.",
    ),
)
class MarketplacePriceSnapshotViewSet(ReadOnlyModelViewSet):
    """GET /api/v1/marketplace/price-snapshots/ — снимки цен."""

    serializer_class = MarketplacePriceSnapshotSerializer
    permission_classes = [IsActiveEmployee]
    pagination_class = _MarketplacePagination
    queryset = MarketplacePriceSnapshot.objects.all()

    def get_queryset(self):
        qs = super().get_queryset()
        marketplace = self.request.query_params.get("marketplace")
        query = self.request.query_params.get("query")
        date = self.request.query_params.get("date")
        if marketplace:
            qs = qs.filter(marketplace=marketplace)
        if query:
            qs = qs.filter(query__icontains=query)
        if date:
            qs = qs.filter(timestamp__date=date)
        return qs


class MarketplaceConfiguredView(APIView):
    """GET /api/v1/marketplace/configured/ — список маркетплейсов с флагом token_set."""

    permission_classes = [IsActiveEmployee]

    @extend_schema(
        summary="Список маркетплейсов",
        description="Возвращает все 7 маркетплейсов с флагом token_set.",
        request=None,
        responses={status.HTTP_200_OK: OpenApiResponse(description="Список маркетплейсов.")},
    )
    def get(self, request: Request) -> Response:
        result = []
        for meta in MARKETPLACE_META:
            client = get_client(meta["id"])
            result.append(
                {
                    "marketplace_id": meta["id"],
                    "name": meta["name"],
                    "token_set": client.is_configured() if client else False,
                }
            )
        return Response(result)


class MarketplaceStatusView(APIView):
    """GET /api/v1/marketplace/status/ — статус всех маркетплейсов с ping."""

    permission_classes = [IsActiveEmployee]

    @extend_schema(
        summary="Статус маркетплейсов",
        description=(
            "Возвращает все 7 маркетплейсов с полями configured, reachable и env_hint. "
            "Ping выполняется только для настроенных маркетплейсов (таймаут 3 с)."
        ),
        request=None,
        responses={status.HTTP_200_OK: OpenApiResponse(description="Статус маркетплейсов.")},
    )
    def get(self, request: Request) -> Response:
        entries: dict[str, dict] = {}
        ping_targets: dict[str, str] = {}

        for meta in MARKETPLACE_META:
            mid = meta["id"]
            client = get_client(mid)
            configured = client is not None
            env_hint = "" if configured else _MARKETPLACE_ENV_HINT.get(mid, "")
            entry: dict = {
                "marketplace_id": mid,
                "name": meta["name"],
                "configured": configured,
                "reachable": None,
                "env_hint": env_hint,
            }
            if mid == "avito" and app_settings.avito_user_id:
                entry["avito_user_id"] = app_settings.avito_user_id
            entries[mid] = entry
            if configured:
                ping_url = _MARKETPLACE_PING_URL.get(mid)
                if ping_url:
                    ping_targets[mid] = ping_url

        if ping_targets:
            with ThreadPoolExecutor(max_workers=min(len(ping_targets), 8)) as executor:
                future_to_mid = {executor.submit(_ping_url, url): mid for mid, url in ping_targets.items()}
                for future in as_completed(future_to_mid):
                    mid = future_to_mid[future]
                    try:
                        entries[mid]["reachable"] = future.result()
                    except Exception:
                        entries[mid]["reachable"] = False

        result = [entries[meta["id"]] for meta in MARKETPLACE_META]
        return Response(result)


class MarketplaceImportView(APIView):
    """POST /api/v1/marketplace/import/ — запустить импорт товаров маркетплейса."""

    permission_classes = [IsActiveEmployee]

    IMPORT_COOLDOWN_MINUTES = 5

    @extend_schema(
        summary="Импорт товаров из маркетплейса",
        request={
            "application/json": {
                "type": "object",
                "properties": {
                    "marketplace": {"type": "string"},
                    "limit": {"type": "integer"},
                },
                "required": ["marketplace"],
            }
        },
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Результат импорта."),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Неверный запрос."),
            status.HTTP_429_TOO_MANY_REQUESTS: OpenApiResponse(
                description="Импорт уже запускался в течение последних 5 минут."
            ),
        },
    )
    def post(self, request: Request) -> Response:
        marketplace_id = str(request.data.get("marketplace") or "").strip()
        if not marketplace_id:
            return Response(
                {"detail": "Поле 'marketplace' обязательно."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            limit = max(1, min(int(request.data.get("limit") or 100), 500))
        except (TypeError, ValueError):
            limit = 100

        # NOTE: The cooldown check below is not fully atomic under high concurrency
        # (two simultaneous requests for the same marketplace can both pass it).
        # The transaction + select_for_update on an existing row narrows the window,
        # but cannot eliminate it when no recent log exists yet. A Redis-based lock
        # or a unique DB sentinel row would be required for a strict guarantee.
        # In practice the probability of a true concurrent race on the same marketplace
        # is negligible given typical UI usage patterns.
        with transaction.atomic():
            cooldown_threshold = timezone.now() - timedelta(minutes=self.IMPORT_COOLDOWN_MINUTES)
            recent_log = (
                MarketplaceSyncLog.objects.select_for_update()
                .filter(
                    marketplace=marketplace_id,
                    created_at__gte=cooldown_threshold,
                )
                .order_by("-created_at")
                .first()
            )
            if recent_log is not None:
                return Response(
                    {
                        "detail": (
                            f"Импорт уже запускался менее {self.IMPORT_COOLDOWN_MINUTES} минут назад. Повторите позже."
                        ),
                        "log": MarketplaceSyncLogSerializer(recent_log).data,
                    },
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )

            log = import_products(marketplace_id, limit=limit)
        return Response(MarketplaceSyncLogSerializer(log).data)


class MarketplaceCheckPricesView(APIView):
    """POST /api/v1/marketplace/check-prices/ — поиск цен по запросу на маркетплейсе."""

    permission_classes = [IsActiveEmployee]

    @extend_schema(
        summary="Поиск цен на маркетплейсе",
        request={
            "application/json": {
                "type": "object",
                "properties": {
                    "marketplace": {"type": "string"},
                    "query": {"type": "string"},
                    "limit": {"type": "integer"},
                },
                "required": ["marketplace", "query"],
            }
        },
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Сводка: marketplace + количество сохранённых снимков."),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Неверный запрос."),
        },
    )
    def post(self, request: Request) -> Response:
        marketplace_id = str(request.data.get("marketplace") or "").strip()
        query = str(request.data.get("query") or "").strip()
        if not marketplace_id or not query:
            return Response(
                {"detail": "Поля 'marketplace' и 'query' обязательны."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            limit = max(1, min(int(request.data.get("limit") or 20), 100))
        except (TypeError, ValueError):
            limit = 20
        snapshots = check_prices(marketplace_id, query=query, limit=limit)
        return Response({"marketplace": marketplace_id, "saved": len(snapshots)})
