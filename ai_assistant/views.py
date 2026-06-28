"""
Представления (views) для приложения ai_assistant.

GET /api/v1/ai/ping/            — проверка доступности LLM-провайдера (любой авторизованный).
GET /api/v1/ai/status/          — агрегаты по AIInteraction за последние 24 часа (только админ).
GET /api/v1/ai/history/         — агрегаты по AIInteraction по дням за последние 7 дней (только админ).
GET /api/v1/ai/provider-status/ — текущий провайдер, его URL/модель и результат ping (IsActiveEmployee).
"""

from __future__ import annotations

import time
from datetime import date, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from django.core.cache import cache
from django.db.models import Avg, Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAdminUser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ai_assistant.models import AIInteraction
from ai_assistant.providers.factory import _is_placeholder_key_with_remote_url, get_llm_provider
from ai_assistant.rag.prompt_builder import redact_for_log
from electronics_network.config import app_settings
from network.permissions import IsActiveEmployee, IsAuthenticatedOrgActive

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractBaseUser

_PING_MESSAGES = [{"role": "user", "content": "ping"}]
_PROVIDER_STATUS_CACHE_KEY = "ai_provider_status"


def _provider_key_configured(provider: str) -> bool:
    """Проверка, задан ли ключ для текущего AI-провайдера в env."""
    if provider == "openai":
        return bool(app_settings.openai_api_key)
    if provider == "yandexgpt":
        return bool(app_settings.yandex_api_key and app_settings.yandex_folder_id)
    if provider == "gigachat":
        return bool(app_settings.gigachat_credentials)
    if provider == "openai_compatible":
        return bool(app_settings.local_llm_base_url)
    return False


class AIPingView(APIView):
    """
    Проверка подключения к LLM-провайдеру.

    Отправляет тестовое сообщение «ping» в языковую модель,
    сохраняет запись AIInteraction и возвращает ответ с метриками.

    Доступ: все аутентифицированные пользователи, включая B2B-клиентов
    независимо от статуса их организации (активная/неактивная/отсутствует).
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Проверка доступности LLM-провайдера",
        description=(
            "Отправляет тестовое сообщение 'ping' настроенному LLM-провайдеру, "
            "записывает взаимодействие и возвращает ответ со статистикой токенов и задержки. "
            "Доступно всем аутентифицированным пользователям. B2B-пользователи получают доступ независимо "
            "от статуса их организации."
        ),
        request=None,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="LLM ответил успешно."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
        },
    )
    def get(self, request: Request) -> Response:
        provider = get_llm_provider()
        t_start = time.monotonic()
        llm_response = provider.chat(_PING_MESSAGES)
        latency_ms = int((time.monotonic() - t_start) * 1000)

        user: AbstractBaseUser = request.user  # type: ignore[assignment]
        AIInteraction.objects.create(
            provider=app_settings.ai_provider,
            input_messages=redact_for_log(_PING_MESSAGES),
            output=llm_response.content,
            tokens_input=llm_response.tokens_input,
            tokens_output=llm_response.tokens_output,
            cost_usd=llm_response.cost_usd,
            latency_ms=latency_ms,
            user=user,
        )

        return Response(
            {
                "provider": app_settings.ai_provider,
                "key_configured": _provider_key_configured(app_settings.ai_provider),
                "response": llm_response.content,
                "tokens_input": llm_response.tokens_input,
                "tokens_output": llm_response.tokens_output,
                "latency_ms": latency_ms,
            }
        )


class AIStatusView(APIView):
    """
    Сводка по AIInteraction за последние 24 часа.

    Только для администраторов (is_staff). Возвращает количество вызовов,
    количество ошибок (output пустой), среднюю задержку и суммарную стоимость.
    """

    permission_classes = [IsAdminUser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Статистика использования AI (последние 24 ч)",
        description=(
            "Возвращает агрегаты AIInteraction за последние 24 часа: всего вызовов, "
            "вызовов с ошибкой (пустой output), среднюю задержку в мс и суммарную стоимость в USD. "
            "Только для администраторов."
        ),
        request=None,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Агрегаты возвращены."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Только для администраторов."),
        },
    )
    def get(self, request: Request) -> Response:
        since = timezone.now() - timedelta(hours=24)
        qs = AIInteraction.objects.filter(created_at__gte=since)
        agg = qs.aggregate(
            total_calls=Count("id"),
            error_calls=Count("id", filter=Q(output="")),
            avg_latency_ms=Coalesce(Avg("latency_ms"), Value(0.0)),
            total_cost_usd=Coalesce(
                Sum("cost_usd"),
                Value(Decimal("0"), output_field=DecimalField(max_digits=12, decimal_places=6)),
            ),
        )
        return Response(
            {
                "provider": app_settings.ai_provider,
                "key_configured": _provider_key_configured(app_settings.ai_provider),
                "window_hours": 24,
                "total_calls": agg["total_calls"],
                "error_calls": agg["error_calls"],
                "avg_latency_ms": int(round(agg["avg_latency_ms"] or 0)),
                "total_cost_usd": str(agg["total_cost_usd"]),
            }
        )


class AIHistoryView(APIView):
    """
    История вызовов AI по дням за последние 7 дней.

    Только для администраторов (is_staff). Возвращает список из 7 дней,
    для каждого — количество вызовов и количество ошибок (пустой output).
    Дни отсортированы по возрастанию (от старых к новым).
    """

    permission_classes = [IsAdminUser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="История вызовов AI за 7 дней (по дням)",
        description=(
            "Возвращает агрегаты AIInteraction по дням за последние 7 дней: "
            "дата, количество вызовов и количество ошибок (пустой output). "
            "Дни без вызовов включены в ответ с нулями. "
            "Только для администраторов."
        ),
        request=None,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="История возвращена."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Только для администраторов."),
        },
    )
    def get(self, request: Request) -> Response:
        today = timezone.now().date()
        since_dt = timezone.now() - timedelta(days=7)

        qs = (
            AIInteraction.objects.filter(created_at__gte=since_dt)
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(
                total_calls=Count("id"),
                error_calls=Count("id", filter=Q(output="")),
            )
            .order_by("day")
        )

        by_day: dict[date, dict] = {row["day"]: row for row in qs}

        days = []
        for offset in range(6, -1, -1):
            d = today - timedelta(days=offset)
            row = by_day.get(d, {})
            days.append(
                {
                    "date": d.isoformat(),
                    "total_calls": row.get("total_calls", 0),
                    "error_calls": row.get("error_calls", 0),
                }
            )

        return Response({"days": days})


def _provider_base_url(provider_name: str) -> str:
    """Вернуть базовый URL API для указанного провайдера из настроек/констант."""
    if provider_name == "openai":
        return "https://api.openai.com/v1"
    if provider_name == "yandexgpt":
        from ai_assistant.providers.yandexgpt_provider import _YANDEX_API_URL

        return _YANDEX_API_URL
    if provider_name == "gigachat":
        from ai_assistant.providers.gigachat_provider import _CHAT_URL

        return _CHAT_URL
    if provider_name == "openai_compatible":
        return app_settings.local_llm_base_url
    return ""


class AIProviderStatusView(APIView):
    """
    GET /api/v1/ai/provider-status/

    Возвращает информацию о текущем LLM-провайдере и результат лёгкого
    health-запроса к нему.  Результат кэшируется на AI_PROVIDER_STATUS_CACHE_TTL
    секунд (по умолчанию 60) и не сохраняется в БД.

    Поля ответа:
    - ``provider``   — имя провайдера из AI_PROVIDER.
    - ``base_url``   — базовый URL API провайдера.
    - ``model``      — имя модели (берётся из экземпляра провайдера).
    - ``reachable``  — True, если провайдер ответил на тестовый chat-запрос.
    - ``latency_ms`` — время ответа в мс, или null при недоступности.

    Доступен только сотрудникам и администраторам (IsActiveEmployee).
    """

    permission_classes = [IsActiveEmployee]

    @extend_schema(
        summary="Статус AI-провайдера",
        description=(
            "Возвращает имя активного LLM-провайдера, его базовый URL, модель и результат "
            "лёгкого health-ping. reachable=false означает, что провайдер недоступен или некорректно настроен. "
            "latency_ms равен null при недоступности. "
            "model читается напрямую из экземпляра провайдера. "
            "Только для сотрудников и администраторов. "
            "Результат кэшируется на AI_PROVIDER_STATUS_CACHE_TTL секунд (по умолчанию 60)."
        ),
        request=None,
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Статус провайдера возвращён."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Требуется доступ сотрудника."),
        },
    )
    def get(self, request: Request) -> Response:
        provider_name = app_settings.ai_provider
        cache_ttl = app_settings.ai_provider_status_cache_ttl

        cached: dict | None = cache.get(_PROVIDER_STATUS_CACHE_KEY)
        if cached is not None:
            return Response(cached)

        base_url = _provider_base_url(provider_name)
        reachable = False
        latency_ms: int | None = None
        model = ""
        try:
            provider = get_llm_provider()
            raw_model = getattr(provider, "model", "")
            model = raw_model if isinstance(raw_model, str) else ""
            t_start = time.monotonic()
            provider.chat([{"role": "user", "content": "ping"}])
            latency_ms = int((time.monotonic() - t_start) * 1000)
            reachable = True
        except Exception:
            pass

        warning: str | None = None
        if provider_name == "openai_compatible" and _is_placeholder_key_with_remote_url(
            app_settings.local_llm_api_key, app_settings.local_llm_base_url
        ):
            warning = (
                "LOCAL_LLM_API_KEY is still the default placeholder 'lm-studio' "
                "but LOCAL_LLM_BASE_URL points to a remote host. "
                "Set LOCAL_LLM_API_KEY to your actual API key."
            )

        result = {
            "provider": provider_name,
            "base_url": base_url,
            "model": model,
            "reachable": reachable,
            "latency_ms": latency_ms,
            "warning": warning,
        }

        if cache_ttl > 0:
            cache.set(_PROVIDER_STATUS_CACHE_KEY, result, timeout=cache_ttl)

        return Response(result)
