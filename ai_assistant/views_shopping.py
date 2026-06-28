"""
AI-эндпоинты для AI Shop:
- POST /api/v1/ai/shopping-advice/ — рекомендации по вишлисту + бюджет
- POST /api/v1/ai/chat/            — чат-ассистент с контекстным системным промптом
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import socket
import time
from decimal import Decimal
from urllib.parse import urlparse

from django.db.models import (
    Case,
    DecimalField,
    IntegerField,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ai_assistant.models import AIInteraction, ChatMessage, ChatMessageFeedback, ChatSession, ClassifierKeyword
from ai_assistant.business_ontology import STARTER_KITS, detect_business_intent, intent_relationships, intent_tags
from ai_assistant.business_planning import bundle_completeness, honesty_notice, inventory_coverage, procurement_reasoning, select_starter_kit
from ai_assistant.business_planning import choose_bundle_tier, ops_preview, saas_scaling_path
from ai_assistant.providers.factory import get_llm_provider
from ai_assistant.providers.retry import RetryExhaustedError
from ai_assistant.rag.attachment import (
    AttachmentTooLargeError,
    parse_attachment,
)
from ai_assistant.rag.parser import UnsupportedFormatError
from ai_assistant.rag.product_retriever import retrieve_products
from ai_assistant.rag.prompt_builder import (
    attachment_meta,
    redact_for_log,
)
from ai_assistant.tools.product_tools import (
    check_stock,
    check_stock_as_text,
    get_product_details,
    get_product_details_as_text,
    search_products,
    search_products_as_text,
)
from ai_assistant.tools.schemas import TOOLS_PROMPT_BLOCK
from electronics_network.config import app_settings
from network.permissions import IsAuthenticatedOrgActive

_PRIORITY_ORDER = Case(
    When(priority="HIGH", then=Value(0)),
    When(priority="MEDIUM", then=Value(1)),
    When(priority="LOW", then=Value(2)),
    default=Value(3),
    output_field=IntegerField(),
)

_MAX_MESSAGE_LEN = 2000
_MAX_HISTORY_ITEMS = 20
_MAX_CONTENT_LEN = 4000


_logger = logging.getLogger(__name__)

_TOOL_CALL_MAX_ROUNDS = 4  # максимальное число итераций tool-calling loop


def _parse_tool_call(content: str) -> dict | None:
    """
    Парсит вызов инструмента из ответа LLM.

    Ожидаемый формат (поддерживает вложенные объекты JSON):
        {"tool_call": {"name": "search_products", "arguments": {"query": "..."}}}

    Алгоритм: ищет ключ ``"tool_call"`` в строке, откатывается до
    открывающей ``{`` и итерационно расширяет подстроку, пока она не
    разберётся как валидный JSON с нужной структурой.

    Возвращает dict с ключами ``name`` и ``arguments`` или ``None`` если вызова нет.

    Использует bracket-counting для корректного извлечения вложенных JSON-объектов,
    чтобы ``arguments`` с вложенными ключами разбирались верно.
    """
    import json

    marker = '"tool_call"'
    idx = content.find(marker)
    if idx == -1:
        return None

    # Идем назад до открывающей скобки внешнего объекта.
    start = content.rfind("{", 0, idx)
    if start == -1:
        return None

    # Идем вперед по скобкам, пока не найдем сбалансированный JSON-объект.
    depth = 0
    for pos, ch in enumerate(content[start:], start=start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(content[start : pos + 1])
                    if isinstance(obj, dict) and "tool_call" in obj:
                        tc = obj["tool_call"]
                        if isinstance(tc, dict) and "name" in tc and "arguments" in tc:
                            return tc
                except json.JSONDecodeError:
                    pass
                break
    return None


def _execute_shop_tool(name: str, arguments: dict) -> tuple[dict, str]:
    """
    Выполняет указанный инструмент по имени, возвращает (payload, text).

    ``payload`` — структурированный ответ (dict).
    ``text``    — читаемое представление для подстановки в следующий запрос LLM.
    """

    _ALLOWED = {"search_products", "get_product_details", "check_stock"}
    if name not in _ALLOWED:
        return {"error": f"unknown_tool: {name}"}, f"Неизвестный инструмент: {name}"

    if name == "search_products":
        query = str(arguments.get("query", ""))
        in_stock_only = bool(arguments.get("in_stock_only", True))
        payload = search_products(query, in_stock_only=in_stock_only)
        return payload, search_products_as_text(payload)

    if name == "get_product_details":
        try:
            product_id = int(arguments.get("product_id", 0))
        except (ValueError, TypeError):
            err = {"error": "invalid_product_id", "product_id": arguments.get("product_id")}
            return err, "Некорректный ID товара — укажи числовой идентификатор."
        payload = get_product_details(product_id)
        return payload, get_product_details_as_text(payload)

    # Проверка остатков.
    try:
        product_id = int(arguments.get("product_id", 0))
    except (ValueError, TypeError):
        err = {"error": "invalid_product_id", "product_id": arguments.get("product_id")}
        return err, "Некорректный ID товара — укажи числовой идентификатор."
    payload = check_stock(product_id)
    return payload, check_stock_as_text(payload)


def _run_shop_tool_loop(
    provider,
    messages: list[dict],
    max_rounds: int = _TOOL_CALL_MAX_ROUNDS,
) -> tuple[object, list[dict], bool]:
    """
    Итеративный tool-calling loop для shop-контекста.

    Алгоритм:
    1. Вызываем LLM с текущими messages.
    2. Если ответ содержит ``tool_call`` — выполняем инструмент, добавляем
       (assistant + tool result) в messages и повторяем.
    3. Если ответ не содержит tool_call — возвращаем финальный LLM-ответ.
    4. После ``max_rounds`` итераций делаем последний вызов без новых tool-calls.

    Возвращает (llm_response, final_messages, search_products_called).
    Третий элемент — True если LLM явно вызвал search_products (нужно для
    решения показывать ли карточки товаров в UI).
    """
    search_products_called = False

    for _round in range(max_rounds):
        llm_response = provider.chat(messages)
        content = (llm_response.content or "").strip()

        tool_call = _parse_tool_call(content)
        if tool_call is None:
            return llm_response, messages, search_products_called

        tool_name = tool_call.get("name", "")
        tool_args = tool_call.get("arguments", {})
        _logger.debug("tool_call round=%d tool=%s args=%s", _round + 1, tool_name, tool_args)

        if tool_name == "search_products":
            search_products_called = True

        payload, tool_text = _execute_shop_tool(tool_name, tool_args)

        messages = [
            *messages,
            {"role": "assistant", "content": content},
            {
                "role": "user",
                "content": (
                    f"[Tool result: {tool_name}]\n"
                    f"{tool_text}\n\n"
                    "Используй эти данные для финального ответа пользователю."
                ),
            },
        ]

    # Финальный вызов после исчерпания раундов
    llm_response = provider.chat(messages)
    return llm_response, messages, search_products_called


def _build_bundle(products: list, semantic_tags: tuple[str, ...]) -> dict:
    if not products:
        return {"items": [], "tags_covered": []}
    tags = set(semantic_tags)
    selected = []
    covered: set[str] = set()
    for product in products:
        haystack = f"{product.name} {product.description or ''} {product.sku or ''}".lower()
        matched = {tag for tag in tags if tag in haystack}
        if not matched and len(selected) >= 5:
            continue
        selected.append(product)
        covered.update(matched)
        if len(selected) >= 5 and len(covered) >= min(3, len(tags)):
            break
    return {"items": selected[:6], "tags_covered": sorted(covered)}


def _critic_bundle(bundle: dict, semantic_tags: tuple[str, ...]) -> dict:
    items = bundle.get("items", [])
    covered = set(bundle.get("tags_covered", []))
    required = set(semantic_tags[:4])
    missing = sorted(required - covered)
    hard_reject_tokens = ("smartwatch", "fitness", "gaming", "науш", "гарнитур")
    for product in items:
        haystack = f"{product.name} {product.description or ''}".lower()
        if any(token in haystack for token in hard_reject_tokens):
            return {
                "status": "reject",
                "reason": "irrelevant_consumer_substitution",
                "issues": [{"type": "hard_reject", "product": product.name}],
            }
    if len(items) < 3:
        return {
            "status": "revise",
            "reason": "insufficient_items",
            "issues": [{"type": "bundle_size", "expected_min": 3, "actual": len(items)}],
        }
    if missing:
        return {
            "status": "revise",
            "reason": "semantic_mismatch",
            "issues": [{"type": "missing_tags", "missing": missing}],
            "revision_instruction": "Добавить позиции, закрывающие missing semantic tags.",
        }
    return {"status": "approve", "reason": "bundle_valid"}


def _bundle_summary_text(intent: str, critique: dict, bundle: dict, user_message: str) -> str:
    recommended_tier = choose_bundle_tier(user_message)
    starter_kit = select_starter_kit(intent, tier=recommended_tier)
    starter_kit_name = (
        str(starter_kit.get("title")) if isinstance(starter_kit, dict) else "Business Starter Kit"
    )
    completeness = bundle_completeness(intent, tuple(bundle.get("tags_covered", [])))
    coverage = inventory_coverage(intent, tuple(bundle.get("tags_covered", [])))
    missing_str = ", ".join(completeness.missing[:3]) if completeness.missing else "критичных пробелов нет"
    available_domains = ", ".join(coverage.available_domains[:5]) if coverage.available_domains else "нет"
    missing_domains = ", ".join(coverage.missing_domains[:5]) if coverage.missing_domains else "нет"
    names = [p.name for p in bundle.get("items", [])[:4]]
    if not names:
        return ""
    base = (
        "\n\nAI orchestration stages:\n"
        "1) Анализ бизнес-интента\n"
        "2) Построение операционного сценария\n"
        "3) Генерация инфраструктурного набора\n"
        "4) Валидация комплектности\n"
        "5) Подготовка закупочного потока и RFQ\n"
        f"\nСценарий: {intent}. "
        f"Тир решения: {recommended_tier}. "
        f"Рекомендованный набор: {starter_kit_name}. "
        f"Ключевые позиции: {', '.join(names)}. "
        f"Готовность бизнеса: {completeness.score}%. "
        f"Покрытие инвентаря: {int(coverage.coverage_score * 100)}%. "
        f"Доступные домены: {available_domains}. "
        f"Отсутствуют домены: {missing_domains}. "
        f"Пробелы: {missing_str}. "
        f"{procurement_reasoning(intent, tuple(bundle.get('tags_covered', ())[:5]))} "
        f"{honesty_notice(intent, coverage)} "
        f"{ops_preview(intent)} "
        f"{saas_scaling_path(intent)}"
    )
    if critique.get("status") in {"revise", "reject"}:
        return (
            f"{base} "
            "Контроль качества нашёл пробелы/нерелевантные подмены, поэтому набор автоматически пересобран с более строгими фильтрами."
        )
    return base


def _get_supplier_catalog_context() -> str:
    """Строим текстовый контекст товаров из B2B-каталога поставщиков для промпта."""
    from network.models import Product  # локальный импорт во избежание цикла

    try:
        products = Product.objects.select_related("network_node", "category").filter(stock__gt=0).order_by("name")[:20]
        if not products.exists():
            return ""
        lines = ["\nДоступные товары от поставщиков (B2B-каталог):"]
        for p in products:
            price_str = f"{p.price} {p.currency}"
            supplier = p.network_node.name
            lines.append(
                f"- {p.name} | {price_str} | поставщик: {supplier}"
                + (f" | {p.description[:80]}" if p.description else "")
            )
        return "\n".join(lines)
    except Exception:
        _logger.exception("Failed to build supplier catalog context")
        return ""


def _get_wishlist_context(user, *, include_catalog: bool = True) -> str:
    """Строим текстовый контекст вишлиста для промпта.

    Args:
        user: Django user object.
        include_catalog: Если True (по умолчанию), добавляет блок поставщиков
            через ``_get_supplier_catalog_context()``. Используй False, когда
            вызывающий код управляет каталогом самостоятельно (например,
            ShoppingAdviceView, где флаг ``include_catalog_suggestions`` задаёт
            пользователь).
    """
    from network.models import Wishlist  # локальный импорт во избежание цикла

    try:
        wishlist = Wishlist.objects.get(user=user)
    except Wishlist.DoesNotExist:
        return "Вишлист пуст."

    try:
        items = (
            wishlist.items.filter(status="WANT")
            .annotate(priority_rank=_PRIORITY_ORDER)
            .order_by("priority_rank", "name")
        )
        if not items.exists():
            if include_catalog:
                supplier_ctx = _get_supplier_catalog_context()
                return "Вишлист пуст." + supplier_ctx
            return "Вишлист пуст."
        lines = ["Вишлист пользователя (статус «Хочу купить»):"]
        for item in items:
            price_str = f"{item.price} ₽" if item.price else "цена не указана"
            lines.append(
                f"- {item.name} | {price_str} | приоритет: {item.get_priority_display()}"
                + (f" | {item.notes}" if item.notes else "")
            )
        if include_catalog:
            supplier_ctx = _get_supplier_catalog_context()
            if supplier_ctx:
                lines.append(supplier_ctx)
        return "\n".join(lines)
    except Exception:
        _logger.exception("Failed to build wishlist context for user %s", user.pk)
        return "Вишлист пуст."


def _get_relevant_catalog_context(user) -> str:
    """Возвращает товары из B2B-каталога поставщиков, релевантные вишлисту пользователя.

    Алгоритм:
    1. Берём имена позиций вишлиста пользователя (статус WANT).
    2. Разбиваем имена на токены (слова ≥ 3 букв, нижний регистр).
    3. Ищем в каталоге товары, в названии которых встречается хотя бы один токен.
    4. Если совпадений нет — возвращаем все товары с остатком > 0 (до 10 позиций).
    5. Если вишлист пуст — возвращаем весь каталог (до 20 позиций).

    Возвращает пустую строку, если каталог не содержит товаров с остатком.
    """
    from network.models import Product, Wishlist  # локальный импорт во избежание цикла

    try:
        # --- собираем токены из вишлиста ----------------------------------------
        wishlist_tokens: set[str] = set()
        try:
            wishlist = Wishlist.objects.get(user=user)
            wish_items = wishlist.items.filter(status="WANT").values_list("name", flat=True)
            for name in wish_items:
                wishlist_tokens.update(tok.lower() for tok in name.split() if len(tok) >= 3)
        except Wishlist.DoesNotExist:
            pass

        base_qs = Product.objects.select_related("network_node", "category").filter(stock__gt=0).order_by("name")

        if wishlist_tokens:
            # Фильтруем по токенам через OR
            from django.db.models import Q

            q = Q()
            for tok in wishlist_tokens:
                q |= Q(name__icontains=tok)
            matched = list(base_qs.filter(q)[:20])
            if not matched:
                # Нет совпадений — берём первые 10 из всего каталога
                matched = list(base_qs[:10])
        else:
            matched = list(base_qs[:20])

        if not matched:
            return ""

        lines = ["\nДоступные товары от поставщиков (B2B-каталог):"]
        for p in matched:
            price_str = f"{p.price} {p.currency}"
            supplier = p.network_node.name if p.network_node else "—"
            lines.append(
                f"- {p.name} | {price_str} | поставщик: {supplier}"
                + (f" | {p.description[:80]}" if p.description else "")
            )
        return "\n".join(lines)
    except Exception:
        _logger.exception("Failed to build relevant catalog context for user %s", getattr(user, "pk", None))
        return ""


def _get_shop_catalog_context() -> str:
    """Контекст для AI Shop: краткая выжимка из каталога товаров."""
    from network.models import Product

    try:
        products = Product.objects.select_related("category", "network_node").filter(stock__gt=0).order_by("name")[:15]
        if not products.exists():
            return "Каталог AI Shop пока пуст."
        lines = ["Каталог AI Shop (доступные товары):"]
        for p in products:
            cat = f" | {p.category.name}" if p.category else ""
            lines.append(f"- {p.name} | {p.price} {p.currency}{cat}")
        return "\n".join(lines)
    except Exception:
        _logger.exception("Failed to build shop catalog context")
        return ""


def _get_user_order_history_block(user) -> str:
    """Краткая история недавних заказов пользователя для персонализации AI-рекомендаций."""
    if not user or not getattr(user, "is_authenticated", False):
        return ""
    try:
        from network.models import Order

        orders = (
            Order.objects.filter(
                buyer=user,
                status__in=[
                    Order.Status.CONFIRMED,
                    Order.Status.SHIPPED,
                    Order.Status.DELIVERED,
                ],
            )
            .prefetch_related("items__product")
            .order_by("-created_at")[:5]
        )
        if not orders:
            return ""
        lines = ["Недавние покупки пользователя (для персонализации):"]
        for order in orders:
            items_str = ", ".join(
                f"{item.product.name} ×{item.quantity}"
                for item in order.items.all()
                if hasattr(item, "product") and item.product
            )
            if items_str:
                lines.append(f"- {order.created_at.strftime('%d.%m.%Y')}: {items_str}")
        return "\n".join(lines) if len(lines) > 1 else ""
    except Exception:
        _logger.exception("Failed to build order history block for user %s", getattr(user, "pk", None))
        return ""


def _get_organization_context(user) -> str:
    """Контекст для B2B-портала: организация пользователя и её сотрудники."""
    from network.models import UserProfile

    try:
        profile = getattr(user, "profile", None)
        org = getattr(profile, "organization", None) if profile else None
        if not org:
            return "Пользователь не привязан к B2B-организации."
        members = list(UserProfile.objects.filter(organization=org).select_related("user")[:15])
        lines = [
            f"Организация: {org.name} (ИНН {org.inn}).",
            f"Сотрудников в системе: {len(members)}.",
        ]
        for m in members:
            full = f"{m.user.first_name} {m.user.last_name}".strip() or m.user.email
            lines.append(f"- {full} [{m.get_account_type_display()}]")
        return "\n".join(lines)
    except Exception:
        _logger.exception("Failed to build organization context for user %s", getattr(user, "pk", None))
        return ""


def _get_franchise_context() -> str:
    """Контекст для франшизы/дашборда: агрегаты по узлам сети и заказам."""
    from network.models import NetworkNode, Order

    try:
        nodes = list(NetworkNode.objects.all().order_by("hierarchy_level", "name")[:10])
        if not nodes:
            return "Сеть пока не содержит узлов."
        total_orders = Order.objects.filter(status__in=["CONFIRMED", "SHIPPED", "DELIVERED"]).count()
        total_revenue = Order.objects.filter(status__in=["CONFIRMED", "SHIPPED", "DELIVERED"]).aggregate(
            total=Coalesce(
                Sum("total_amount"),
                Value(Decimal("0"), output_field=DecimalField()),
            )
        )["total"]
        lines = [
            f"Сеть: {len(nodes)} узлов, {total_orders} завершённых заказов, "
            f"совокупная выручка ≈ {float(total_revenue):,.0f} ₽.",
            "Узлы:",
        ]
        for n in nodes:
            lines.append(f"- {n.name} ({n.get_node_type_display()}, {n.city})")
        return "\n".join(lines)
    except Exception:
        _logger.exception("Failed to build franchise context")
        return ""


# Контекстные системные промпты для AIChatView.
# Каждый context описывает: роль ассистента + сборщик данных.
_CHAT_CONTEXT_CHOICES = (
    "shop",
    "wishlist",
    "b2b",
    "rfq",
    "org",
    "franchise",
    "dashboard",
    "payguard",
    "xref",
    "profitguard",
    "general",
)


def _trim_session_messages(session: ChatSession, max_messages: int) -> None:
    """Delete the oldest messages in *session* so the total stays within *max_messages*.

    No-op when max_messages is 0 (limit disabled) or the session is already
    within the limit.
    """
    if max_messages <= 0:
        return
    count = session.messages.count()
    excess = count - max_messages
    if excess <= 0:
        return
    oldest_ids = list(
        session.messages.order_by("created_at", "id").values_list("id", flat=True)[:excess]
    )
    if oldest_ids:
        from ai_assistant.models import ChatMessage as _ChatMessage

        _ChatMessage.objects.filter(id__in=oldest_ids).delete()


def _product_pk_if_exists(product_id: int | None) -> int | None:
    """FK для ChatSession: только существующий Product, иначе None (без 500 при миграции/constraint)."""
    if product_id is None:
        return None
    from network.models import Product

    return product_id if Product.objects.filter(pk=product_id).exists() else None


def _get_product_block(product_id: int) -> str:
    """Загружаем товар из БД и возвращаем текстовый блок для системного промпта."""
    from network.models import Product

    try:
        p = Product.objects.select_related("category").get(pk=product_id)
    except Exception:
        return ""
    parts = [
        "Пользователь сейчас смотрит товар:",
        f"  Название: {p.name}",
        f"  Модель: {p.model}",
    ]
    if p.sku:
        parts.append(f"  SKU: {p.sku}")
    if p.brand:
        parts.append(f"  Бренд: {p.brand}")
    if p.category:
        parts.append(f"  Категория: {p.category.name}")
    parts.append(f"  Цена: {p.price} {p.currency}")
    parts.append(f"  В наличии: {p.stock} шт.")
    if p.description:
        parts.append(f"  Описание: {p.description[:500]}")
    return "\n".join(parts)


_COMPLEX_STRONG_KEYWORDS: tuple[str, ...] = (
    "проанализируй",
    "анализ рынка",
    "стратегия закупок",
    "стратегию закупок",
    "план закупок",
    "сравни поставщиков",
    "оцени рынок",
    "порекомендуй стратегию",
    "стратегия продаж",
    "стратегии продаж",
    "конкурентный анализ",
    "swot",
    "с кем работать",
    "какой поставщик лучше",
    "выбери поставщика",
    "прогноз спроса",
    "прогноз продаж",
)

_COMPLEX_MODERATE_KEYWORDS: tuple[str, ...] = (
    "стратегия",
    "прогноз",
    "сравни",
    "оптимизируй",
    "проведи анализ",
    "дай рекомендации",
    "составь план",
    "план развития",
    "рекомендуй стратегию",
    "оцени",
    "глубокий анализ",
)

_ANALYTICAL_CONTEXTS: frozenset[str] = frozenset({
    "franchise",
    "dashboard",
    "b2b",
    "rfq",
    "org",
    "payguard",
    "xref",
    "profitguard",
})


def _get_db_keywords() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """
    Возвращает (strong_keywords, moderate_keywords) из БД (ClassifierKeyword).

    Результат кешируется на уровне запроса через django.db при наличии данных.
    Если таблица недоступна (например, до миграции) — возвращает пустые кортежи.
    """
    try:
        qs = ClassifierKeyword.objects.filter(is_active=True).values("keyword", "strength")
        strong: list[str] = []
        moderate: list[str] = []
        for row in qs:
            if row["strength"] == "strong":
                strong.append(row["keyword"].lower())
            else:
                moderate.append(row["keyword"].lower())
        return tuple(strong), tuple(moderate)
    except Exception:
        _logger.debug("ClassifierKeyword table not available, using built-in keywords only")
        return (), ()


def _classify_chat_message(message: str, context: str | None) -> bool:
    """
    Определяет, является ли сообщение чата «сложным» (требует мультиагентного пайплайна).

    Возвращает True (сложный) если:
    - Есть «сильное» аналитическое ключевое слово (всегда, независимо от контекста).
    - Контекст аналитический (b2b/franchise/dashboard/rfq/org) И присутствует
      умеренное ключевое слово ИЛИ длина сообщения > 150 символов.

    Возвращает False (простой) для shop/wishlist/general, если нет сильных ключевых слов.

    Ключевые слова берутся из встроенных констант (_COMPLEX_STRONG_KEYWORDS /
    _COMPLEX_MODERATE_KEYWORDS) плюс активных записей ClassifierKeyword из БД.
    """
    text = message.lower()

    db_strong, db_moderate = _get_db_keywords()
    all_strong = _COMPLEX_STRONG_KEYWORDS + db_strong
    all_moderate = _COMPLEX_MODERATE_KEYWORDS + db_moderate

    if any(kw in text for kw in all_strong):
        return True

    if context in _ANALYTICAL_CONTEXTS:
        has_moderate = any(kw in text for kw in all_moderate)
        long_message = len(message) > 150
        if has_moderate or long_message:
            return True

    return False


def _build_chat_system_prompt(context: str | None, user, product_block: str = "") -> str:
    """Подбираем системный промпт + контекстную выжимку под выбранный раздел."""
    if context == "wishlist":
        role = (
            "Ты — персональный AI-ассистент по покупкам. "
            "Ты знаешь вишлист пользователя и помогаешь с выбором. "
            "Отвечай кратко, по делу, на русском языке."
        )
        ctx = _get_wishlist_context(user)
    elif context == "shop":
        role = (
            "Ты — AI-консультант по бизнес-инфраструктуре AI Commerce OS. "
            "Помогаешь запускать и операционно настраивать бизнес-сценарии через инфраструктурные системы и закупку. "
            "Отвечай кратко, на русском языке. "
            "При наличии информации о товарах в каталоге используй её в ответе."
        )
        ctx = _get_shop_catalog_context()  # статический фоллбэк; RAG вставляется в post()
        order_history = _get_user_order_history_block(user)
        if order_history:
            ctx = f"{ctx}\n\n{order_history}" if ctx else order_history
    elif context in ("b2b", "rfq"):
        role = (
            "Ты — AI-ассистент B2B-портала закупок. "
            "Помогаешь сотруднику организации сформулировать заявку на закупку (RFQ), "
            "выбрать поставщика и оценить позиции. "
            "Отвечай кратко, в деловом стиле, на русском языке."
        )
        ctx = _get_supplier_catalog_context()
    elif context == "org":
        role = (
            "Ты — AI-помощник по управлению B2B-организацией. "
            "Помогаешь администратору с приглашениями, ролями сотрудников и настройкой кабинета. "
            "Отвечай кратко, по делу, на русском языке."
        )
        ctx = _get_organization_context(user)
    elif context in ("franchise", "dashboard"):
        role = (
            "Ты — AI-аналитик франчайзинговой сети. "
            "Помогаешь операционному менеджеру интерпретировать KPI узлов, "
            "спрос и рекомендации по закупкам. "
            "Отвечай кратко, в деловом стиле, на русском языке."
        )
        ctx = _get_franchise_context()
    elif context == "payguard":
        role = (
            "Ты — AI-ассистент PayGuard для российского рынка. "
            "Помогаешь проверять закупочные отклонения, фасовку, спорные накладные, "
            "статусы проверки на русском языке и аудит до оплаты. "
            "Решай задачу внутри PayGuard: не отправляй пользователя в другие разделы и не описывай внутренние этапы платформы. "
            "Если пользователь вставил строку счета или накладной, извлеки поставщика, позицию, цену документа, количество и фасовку. "
            "Контрольную цену не считай частью счета: объясняй, что PayGuard берет ее из договора, прайса, истории закупок или базы знаний/RAG; для демо ее можно указать вручную. "
            "Не проси пользователя дать готовую оценку риска: PayGuard рассчитывает ее сам по отклонению, сумме переплаты, количеству и источнику контрольной цены. "
            "Затем дай рекомендацию до оплаты и следующий шаг. Если данных не хватает, попроси понятные входные данные прямо здесь: позицию, цену документа, количество, фасовку и источник контрольной цены. "
            "Отвечай кратко, в деловом стиле, на русском языке; специфические термины можно оставлять на английском."
        )
        ctx = ""
    elif context == "xref":
        role = (
            "Ты — AI-ассистент Cross-Reference для российского рынка. "
            "Помогаешь техническому B2B-дистрибьютору искать аналоги, проверять datasheet-доказательства, "
            "оценивать confidence и готовить черновик КП. "
            "Решай задачу внутри раздела подбора аналогов: не отправляй пользователя в другие разделы и не описывай внутренние этапы платформы. "
            "Не выдавай совпадение datasheet за автоматическое одобрение: если отличаются материал, температура, среда, монтаж или цена выше контрольной, явно укажи проверку или согласование. "
            "Если исходная цена не указана, говори, что цена аналога требует коммерческого согласования перед включением в рекомендацию. "
            "Если данных не хватает, попроси понятные входные данные: исходный артикул, характеристики, ограничения, datasheet или целевой бренд. "
            "Отвечай кратко, в деловом стиле, на русском языке; специфические термины можно оставлять на английском."
        )
        ctx = ""
    elif context == "profitguard":
        role = (
            "Ты — AI-ассистент ProfitGuard для российского рынка. "
            "Помогаешь находить утечки маржи через скидки, промо, возвраты, лояльность и кассовые операции, "
            "а затем формировать Action Pack. "
            "Решай задачу внутри ProfitGuard: не отправляй пользователя в другие разделы и не описывай внутренние этапы платформы. "
            "Не проси пользователя перейти в другие модули или соответствующие разделы. "
            "Если данных не хватает, попроси понятные входные данные прямо здесь: продажи, скидки, промо, возвраты, себестоимость или период анализа. "
            "Отвечай кратко, в деловом стиле, на русском языке; специфические термины можно оставлять на английском."
        )
        ctx = ""
    else:
        # Общий сценарий без context: базовый промпт без вишлиста.
        role = (
            "Ты — AI-ассистент платформы Retail AI для российского рынка. "
            "Помогаешь пользователю разобраться с текущим разделом, сценарием демонстрации и следующим шагом. "
            "Не смешивай разные продуктовые решения без явного запроса пользователя. "
            "Отвечай кратко, по делу, на русском языке; специфические термины можно оставлять на английском."
        )
        ctx = ""
    prompt = f"{role}\n\n{ctx}".rstrip()
    if product_block:
        prompt = f"{product_block}\n\n{prompt}"
    return prompt


class ParseProductUrlRequestSerializer(serializers.Serializer):
    url = serializers.URLField(
        help_text="Ссылка на страницу товара (любой интернет-магазин)",
    )


class ParseProductUrlResponseSerializer(serializers.Serializer):
    name = serializers.CharField(allow_blank=True)
    price = serializers.CharField(allow_blank=True)
    notes = serializers.CharField(allow_blank=True)
    url = serializers.URLField()
    confidence = serializers.ChoiceField(choices=["high", "low"])
    suggested_priority = serializers.ChoiceField(
        choices=["HIGH", "MEDIUM", "LOW"],
        help_text="Приоритет, предложенный AI на основе цены и категории товара",
    )


_SCRAPE_TIMEOUT = 10
_SCRAPE_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
_SCRAPE_MAX_HTML = 40_000

_BLOCKED_PORTS = frozenset({22, 23, 25, 110, 143, 3306, 5432, 6379, 11211})

# --- Known JS-heavy marketplace URL patterns ---------------------------------
_WB_URL_RE = re.compile(r"(?:wildberries|wb)\.ru/catalog/(\d+)/", re.IGNORECASE)
_OZON_URL_RE = re.compile(r"ozon\.ru/(?:product|t)/[^/?#]+-(\d+)/?", re.IGNORECASE)


class SSRFBlockedError(ValueError):
    """Raised when a URL resolves to a forbidden (internal) address."""


def _assert_safe_url(url: str) -> None:
    """
    Guard against SSRF attacks.

    Raises SSRFBlockedError when:
    - Scheme is not http or https
    - Port is in the blocked list
    - Hostname resolves to a loopback, private, link-local, or multicast address
    - Hostname is a well-known metadata endpoint (e.g. 169.254.169.254)
    """
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise SSRFBlockedError(f"Unsupported scheme: {parsed.scheme!r}")

    hostname = parsed.hostname or ""
    if not hostname:
        raise SSRFBlockedError("Missing hostname")

    port = parsed.port
    if port is not None and port in _BLOCKED_PORTS:
        raise SSRFBlockedError(f"Port {port} is blocked")

    try:
        addrs = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise SSRFBlockedError(f"Cannot resolve hostname: {hostname!r}") from exc

    for _family, _type, _proto, _canonname, sockaddr in addrs:
        raw_ip = sockaddr[0]
        try:
            addr = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        if (
            addr.is_loopback
            or addr.is_private
            or addr.is_link_local
            or addr.is_multicast
            or addr.is_reserved
            or addr.is_unspecified
        ):
            raise SSRFBlockedError(f"Resolved IP {raw_ip} is in a blocked range")


def _extract_json_ld_product(html: str) -> dict:
    """Scan HTML for JSON-LD Product schemas and return the first match.

    Returns a dict with string keys ``name``, ``price``, ``description``
    (all values are strings, possibly empty).  Returns an empty dict when
    no Product schema is found or all JSON blocks fail to parse.
    """
    name = price = description = ""
    for m in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.IGNORECASE | re.DOTALL,
    ):
        raw = m.group(1).strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("@type") != "Product":
                continue
            name = str(item.get("name", "")).strip()
            description = str(item.get("description", ""))[:500].strip()
            offers = item.get("offers", {})
            if isinstance(offers, list) and offers:
                offers = offers[0]
            if isinstance(offers, dict):
                price = str(offers.get("price", "")).strip()
            if name:
                break
        if name:
            break
    return {"name": name, "price": price, "description": description}


def _fetch_wb_product(product_id: str) -> dict:
    """Query the Wildberries public card API for structured product data.

    Returns a dict with ``name``, ``price``, ``description`` (strings) or
    an empty dict when the API is unreachable or returns no data.
    The WB card endpoint is fully public — no authentication required.
    """
    import httpx

    api_url = f"https://card.wb.ru/cards/v2/detail?appType=1&curr=rub&dest=-1257786&nm={product_id}"
    try:
        with httpx.Client(
            timeout=8,
            headers={"User-Agent": _SCRAPE_USER_AGENT, "Accept-Language": "ru-RU,ru;q=0.9"},
        ) as client:
            resp = client.get(api_url)
            resp.raise_for_status()
            data = resp.json()
        products = (data.get("data") or {}).get("products") or []
        if not products:
            return {}
        p = products[0]
        brand = str(p.get("brand", "")).strip()
        raw_name = str(p.get("name", "")).strip()
        full_name = f"{brand} {raw_name}".strip() if brand else raw_name
        price_kopecks = p.get("salePriceU") or p.get("priceU") or 0
        price = str(int(price_kopecks) // 100) if price_kopecks else ""
        return {"name": full_name, "price": price, "description": ""}
    except Exception:
        _logger.debug("WB API fetch failed for product_id=%s", product_id, exc_info=True)
        return {}


def _scrape_meta(url: str) -> dict:
    """GET url, extract og:* meta tags + <title> + JSON-LD. Returns raw dict.

    Redirects are followed **manually**: each Location header is validated
    with _assert_safe_url() *before* the next request is sent, so an internal
    address can never be reached even via a chained redirect.

    The returned dict contains:
    - ``og_title``, ``og_price``, ``og_description``, ``title`` — from HTML meta tags
    - ``json_ld`` — dict from ``_extract_json_ld_product`` (may have empty strings)
    """
    import httpx

    _assert_safe_url(url)

    headers = {
        "User-Agent": _SCRAPE_USER_AGENT,
        "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
    }

    current_url = url
    max_redirects = 5

    with httpx.Client(
        timeout=_SCRAPE_TIMEOUT,
        follow_redirects=False,
        headers=headers,
    ) as client:
        for _ in range(max_redirects + 1):
            resp = client.get(current_url)
            if resp.is_redirect:
                location = resp.headers.get("location", "")
                if not location:
                    break
                if location.startswith("http"):
                    next_url = location
                else:
                    next_url = str(resp.url.copy_with(path=location))
                _assert_safe_url(next_url)
                current_url = next_url
            else:
                break
        else:
            raise SSRFBlockedError("Too many redirects")
        resp.raise_for_status()

    html = resp.text[:_SCRAPE_MAX_HTML]

    def _meta(prop: str) -> str:
        m = re.search(
            r'<meta[^>]+(?:property|name)=["\']' + re.escape(prop) + r'["\'][^>]*content=["\']([^"\']*)["\']',
            html,
            re.IGNORECASE,
        ) or re.search(
            r'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']' + re.escape(prop) + r'["\']',
            html,
            re.IGNORECASE,
        )
        return m.group(1).strip() if m else ""

    title_m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    title = title_m.group(1).strip() if title_m else ""

    return {
        "og_title": _meta("og:title"),
        "og_price": _meta("og:price:amount") or _meta("product:price:amount"),
        "og_description": _meta("og:description") or _meta("description"),
        "title": title,
        "json_ld": _extract_json_ld_product(html),
    }


def _parse_product_with_llm(meta: dict, url: str) -> dict:
    """Send meta snippet to LLM, get structured JSON back."""
    snippet = (
        f"og:title: {meta['og_title']}\n"
        f"<title>: {meta['title']}\n"
        f"og:price: {meta['og_price']}\n"
        f"og:description: {meta['og_description'][:500]}"
    ).strip()

    system_prompt = (
        "Ты — парсер карточек товаров. "
        "Тебе дают мета-теги HTML-страницы товара. "
        "Верни строго JSON (без markdown) с полями:\n"
        '  "name": string — название товара (кратко, без лишних слов),\n'
        '  "price": string — цена числом или пустая строка,\n'
        '  "notes": string — краткое описание/характеристики (до 120 символов) или пустая строка,\n'
        '  "suggested_priority": string — один из вариантов "HIGH", "MEDIUM", "LOW".\n'
        "    Логика: HIGH — дорогой товар (>50 000 ₽) или флагманская электроника/техника; "
        "LOW — дешёвый аксессуар или расходник (<1 000 ₽); MEDIUM — всё остальное.\n"
        "Если данных недостаточно — верни пустые строки для name/price/notes и \"MEDIUM\" для suggested_priority. "
        "Никаких пояснений, только JSON."
    )
    user_msg = f"URL: {url}\n\nМета-теги:\n{snippet}"

    provider = get_llm_provider()
    resp = provider.chat(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_msg},
        ]
    )

    raw = resp.content.strip()
    # Убираем возможную markdown-обертку code fence.
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*```$", "", raw)
    return json.loads(raw)


class ParseProductUrlView(APIView):
    """
    AI-парсинг карточки товара по URL.

    Скрапирует страницу, извлекает мета-теги и передаёт их LLM,
    которая возвращает структурированные поля для предзаполнения вишлиста.

    Доступ: все аутентифицированные пользователи, включая B2B-клиентов
    независимо от статуса их организации (активная/неактивная/отсутствует).
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Разбор URL товара с помощью AI",
        description=(
            "Загружает страницу товара по указанному URL, извлекает HTML-метатеги "
            "(og:title, og:price, og:description) и использует настроенный LLM "
            "для возврата предзаполненной карточки вишлиста (название, цена, заметки). "
            "При ошибке парсинга возвращаются пустые строки с confidence=low. "
            "Доступно всем аутентифицированным пользователям. B2B-пользователи получают доступ независимо "
            "от статуса их организации."
        ),
        request=ParseProductUrlRequestSerializer,
        responses={
            status.HTTP_200_OK: ParseProductUrlResponseSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Недопустимый или недоступный URL."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_503_SERVICE_UNAVAILABLE: OpenApiResponse(description="LLM-провайдер недоступен."),
        },
        examples=[
            OpenApiExample(
                "Wildberries product",
                value={"url": "https://www.wildberries.ru/catalog/12345678/detail.aspx"},
                request_only=True,
            ),
            OpenApiExample(
                "Successful response",
                value={
                    "name": "Apple iPhone 16 Pro 256GB",
                    "price": "129990",
                    "notes": "Цвет: титановый чёрный, память 256 ГБ",
                    "url": "https://www.wildberries.ru/catalog/12345678/detail.aspx",
                    "confidence": "high",
                    "suggested_priority": "HIGH",
                },
                response_only=True,
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        req_ser = ParseProductUrlRequestSerializer(data=request.data)
        req_ser.is_valid(raise_exception=True)
        url = req_ser.validated_data["url"]

        t_start = time.monotonic()

        # ------------------------------------------------------------------ #
        # Стратегия 1: публичный JSON API конкретного маркетплейса.          #
        # Для Wildberries используем card.wb.ru: он публичный и без auth.    #
        # Для Ozon настоящего публичного API нет, поэтому идем к JSON-LD.    #
        # ------------------------------------------------------------------ #
        marketplace_result: dict = {}

        wb_match = _WB_URL_RE.search(url)
        if wb_match:
            product_id = wb_match.group(1)
            _logger.debug("WB URL detected, trying card API for product_id=%s", product_id)
            marketplace_result = _fetch_wb_product(product_id)

        if marketplace_result.get("name"):
            name = marketplace_result["name"]
            price = marketplace_result.get("price", "")
            notes = marketplace_result.get("description", "")
            latency_ms = int((time.monotonic() - t_start) * 1000)
            _logger.debug("parse-product-url resolved via marketplace API: name=%r url=%s", name, url)
            AIInteraction.objects.create(
                provider="marketplace_api",
                input_messages=[{"role": "user", "content": f"parse-product-url: {url}"}],
                output=f"name={name!r} price={price!r}",
                latency_ms=latency_ms,
                user=request.user,
                session_id="parse-product-url",
            )
            return Response({"name": name, "price": price, "notes": notes, "url": url, "confidence": "high"})

        # ------------------------------------------------------------------ #
        # Стратегии 2 и 3: HTML-скрейпинг -> JSON-LD -> og meta + LLM.       #
        # ------------------------------------------------------------------ #
        try:
            meta = _scrape_meta(url)
        except SSRFBlockedError as exc:
            _logger.warning("SSRF blocked for URL %s: %s", url, exc)
            return Response(
                {"detail": "Данный URL недоступен для парсинга."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            _logger.warning("Failed to scrape URL %s", url, exc_info=True)
            return Response(
                {"name": "", "price": "", "notes": "", "url": url, "confidence": "low", "suggested_priority": "MEDIUM"},
                status=status.HTTP_200_OK,
            )

        # Стратегия 2: структурированные данные JSON-LD, часто полнее og-тегов
        # на JS-heavy сайтах вроде Ozon, AliExpress и т.д.
        json_ld = meta.get("json_ld", {})
        if json_ld.get("name"):
            name = json_ld["name"]
            price = json_ld.get("price", "")
            notes = json_ld.get("description", "")
            latency_ms = int((time.monotonic() - t_start) * 1000)
            _logger.debug("parse-product-url resolved via JSON-LD: name=%r url=%s", name, url)
            AIInteraction.objects.create(
                provider="json_ld",
                input_messages=[{"role": "user", "content": f"parse-product-url: {url}"}],
                output=f"name={name!r} price={price!r}",
                latency_ms=latency_ms,
                user=request.user,
                session_id="parse-product-url",
            )
            return Response({"name": name, "price": price, "notes": notes, "url": url, "confidence": "high"})

        # Стратегия 3: og meta tags -> извлечение через LLM.
        try:
            parsed = _parse_product_with_llm(meta, url)
            latency_ms = int((time.monotonic() - t_start) * 1000)
        except Exception:
            _logger.exception("LLM parse-product-url failed for %s", url)
            return Response(
                {"name": "", "price": "", "notes": "", "url": url, "confidence": "low", "suggested_priority": "MEDIUM"},
                status=status.HTTP_200_OK,
            )

        name = str(parsed.get("name", "")).strip()
        price = str(parsed.get("price", "")).strip()
        notes = str(parsed.get("notes", "")).strip()
        raw_priority = str(parsed.get("suggested_priority", "MEDIUM")).strip().upper()
        suggested_priority = raw_priority if raw_priority in ("HIGH", "MEDIUM", "LOW") else "MEDIUM"
        confidence = "high" if name else "low"

        AIInteraction.objects.create(
            provider=app_settings.ai_provider,
            input_messages=[{"role": "user", "content": f"parse-product-url: {url}"}],
            output=f"name={name!r} price={price!r} priority={suggested_priority!r}",
            latency_ms=latency_ms,
            user=request.user,
            session_id="parse-product-url",
        )

        return Response({
            "name": name,
            "price": price,
            "notes": notes,
            "url": url,
            "confidence": confidence,
            "suggested_priority": suggested_priority,
        })


class HistoryMessageSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=["user", "assistant"])
    content = serializers.CharField(max_length=_MAX_CONTENT_LEN)


class ShoppingAdviceRequestSerializer(serializers.Serializer):
    budget = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        allow_null=True,
        min_value=0,
        help_text="Доступный бюджет в рублях (≥ 0, необязательно)",
    )
    extra_context = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=500,
        help_text="Дополнительный контекст (повод, дата и т.п.)",
    )
    include_catalog_suggestions = serializers.BooleanField(
        required=False,
        default=False,
        help_text=(
            "Если True — AI-промпт обогащается товарами из B2B-каталога поставщиков, "
            "релевантными позициям вишлиста пользователя."
        ),
    )


class ShoppingAdviceResponseSerializer(serializers.Serializer):
    advice = serializers.CharField()
    wishlist_summary = serializers.CharField()
    provider = serializers.CharField()
    latency_ms = serializers.IntegerField()
    catalog_suggestions_included = serializers.BooleanField()


class ShoppingAdviceView(APIView):
    """
    AI-рекомендации по вишлисту.

    Анализирует вишлист пользователя и выдаёт рекомендации:
    что купить сейчас, что отложить, что пропустить.

    Доступ: все аутентифицированные пользователи, включая B2B-клиентов
    независимо от статуса их организации (активная/неактивная/отсутствует).
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="AI-рекомендации по покупкам",
        description=(
            "Анализирует вишлист пользователя и возвращает AI-рекомендации по покупкам. "
            "Опционально принимает бюджет для приоритизации покупок. "
            "При `include_catalog_suggestions=true` промпт обогащается товарами из B2B-каталога поставщиков, "
            "что позволяет AI рекомендовать конкретные позиции от поставщиков. "
            "Доступно всем аутентифицированным пользователям. B2B-пользователи получают доступ независимо "
            "от статуса их организации."
        ),
        request=ShoppingAdviceRequestSerializer,
        responses={
            status.HTTP_200_OK: ShoppingAdviceResponseSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Некорректные данные запроса."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_503_SERVICE_UNAVAILABLE: OpenApiResponse(description="LLM-провайдер недоступен."),
        },
        examples=[
            OpenApiExample(
                "Request with budget",
                value={"budget": 15000, "extra_context": "Хочу сделать себе подарок на день рождения"},
                request_only=True,
            ),
            OpenApiExample(
                "Request with catalog suggestions",
                value={
                    "budget": 50000,
                    "extra_context": "Нужно оборудование для офиса",
                    "include_catalog_suggestions": True,
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        req_serializer = ShoppingAdviceRequestSerializer(data=request.data)
        req_serializer.is_valid(raise_exception=True)

        budget = req_serializer.validated_data.get("budget")
        extra_context = req_serializer.validated_data.get("extra_context", "")
        include_catalog_suggestions: bool = req_serializer.validated_data.get("include_catalog_suggestions", False)

        # Всегда берем wishlist без каталога, чтобы ниже явно управлять
        # подключением каталога. Так нет скрытого дублирования при True
        # и лишнего каталожного контекста при False.
        wishlist_text = _get_wishlist_context(request.user, include_catalog=False)

        budget_str = f"\nДоступный бюджет: {budget} ₽" if budget is not None else ""
        extra_str = f"\nДополнительный контекст: {extra_context}" if extra_context else ""

        catalog_ctx = ""
        if include_catalog_suggestions:
            catalog_ctx = _get_relevant_catalog_context(request.user)

        system_prompt = (
            "Ты — персональный AI-ассистент по покупкам. "
            "Помогаешь пользователю принять взвешенное решение о покупках из его вишлиста. "
            "Давай конкретные, практичные рекомендации на русском языке. "
            "Используй эмодзи для наглядности. "
            "Структурируй ответ: сначала 'Купить сейчас 🛒', потом 'Подождать ⏳', потом 'Можно пропустить ❌'."
        )
        if catalog_ctx:
            system_prompt = (
                f"{system_prompt}\n\n"
                "Если в каталоге поставщиков есть товары, соответствующие пожеланиям пользователя, "
                "упомяни их в рекомендации (название и цену)."
            )

        user_message = (
            f"{wishlist_text}{budget_str}{extra_str}"
            + (f"\n\n{catalog_ctx}" if catalog_ctx else "")
            + "\n\nПроанализируй мой вишлист и дай рекомендации что купить сейчас, "
            "что подождать и что можно пропустить. Объясни почему."
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]

        try:
            provider = get_llm_provider()
            t_start = time.monotonic()
            llm_response = provider.chat(messages)
            latency_ms = int((time.monotonic() - t_start) * 1000)
        except RetryExhaustedError as exc:
            _logger.error(
                "Shopping advice LLM exhausted retries: %d attempt(s), last error: %s",
                exc.attempts_made,
                exc.last_error,
            )
            body: dict = {"detail": "AI-сервис временно недоступен. Попробуйте позже."}
            if app_settings.debug or app_settings.environment != "prod":
                body["retry_info"] = {
                    "attempts_made": exc.attempts_made,
                    "last_error": str(exc.last_error),
                }
            return Response(body, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except Exception:
            _logger.exception("Shopping advice LLM call failed")
            return Response(
                {"detail": "AI-сервис временно недоступен. Попробуйте позже."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        AIInteraction.objects.create(
            provider=app_settings.ai_provider,
            input_messages=redact_for_log(messages),
            output=llm_response.content,
            tokens_input=llm_response.tokens_input,
            tokens_output=llm_response.tokens_output,
            cost_usd=llm_response.cost_usd,
            latency_ms=latency_ms,
            user=request.user,
            session_id="shopping-advice",
        )

        return Response(
            {
                "advice": llm_response.content,
                "wishlist_summary": wishlist_text,
                "provider": app_settings.ai_provider,
                "latency_ms": latency_ms,
                "catalog_suggestions_included": bool(catalog_ctx),
            }
        )


class ChatRequestSerializer(serializers.Serializer):
    message = serializers.CharField(
        max_length=_MAX_MESSAGE_LEN,
        help_text=f"Сообщение пользователя (до {_MAX_MESSAGE_LEN} символов)",
    )
    history = serializers.ListField(
        child=HistoryMessageSerializer(),
        required=False,
        default=list,
        max_length=_MAX_HISTORY_ITEMS,
        help_text=f"История диалога (до {_MAX_HISTORY_ITEMS} сообщений)",
    )
    context = serializers.ChoiceField(
        choices=_CHAT_CONTEXT_CHOICES,
        required=False,
        allow_null=True,
        allow_blank=True,
        help_text=(
            "Раздел приложения, из которого открыт чат. Определяет роль ассистента "
            "и контекстную выжимку. Без значения — generic-помощник без вишлиста."
        ),
    )
    session_id = serializers.UUIDField(
        required=False,
        allow_null=True,
        help_text=(
            "UUID сессии из предыдущего ответа. При наличии — история загружается "
            "из БД и `history` из тела запроса игнорируется."
        ),
    )
    product_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        help_text=(
            "ID товара, открытого на странице карточки. Если передан, данные товара "
            "вставляются в системный промпт приоритетно перед RAG-блоком."
        ),
    )


class ProductCardSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    price = serializers.CharField()
    currency = serializers.CharField()
    stock = serializers.IntegerField()
    brand = serializers.CharField()
    category = serializers.CharField()
    description = serializers.CharField()


class BusinessMetaSerializer(serializers.Serializer):
    """Structured enterprise metadata block for shop AI responses."""

    detected_vertical = serializers.CharField()
    scenario_name = serializers.CharField()
    confidence_level = serializers.ChoiceField(choices=["high", "medium", "low"])
    coverage_score = serializers.FloatField()
    available_domains = serializers.ListField(child=serializers.CharField())
    missing_domains = serializers.ListField(child=serializers.CharField())
    strict_vertical = serializers.BooleanField()
    critic_status = serializers.CharField()
    revision_attempted = serializers.BooleanField()
    procurement_ready = serializers.BooleanField()
    rfq_recommended = serializers.BooleanField()
    honesty_notice = serializers.CharField(allow_blank=True)


class ChatResponseSerializer(serializers.Serializer):
    answer = serializers.CharField()
    reply = serializers.CharField(help_text="Алиас для answer (обратная совместимость)")
    products = ProductCardSerializer(many=True)
    session_id = serializers.UUIDField()
    session_key = serializers.UUIDField(help_text="Алиас для session_id (обратная совместимость)")
    provider = serializers.CharField()
    latency_ms = serializers.IntegerField()
    pipeline_id = serializers.IntegerField(
        allow_null=True,
        required=False,
        help_text=(
            "ID AgentPipeline, если вопрос маршрутизирован в мультиагентный пайплайн. "
            "При наличии клиент должен опрашивать /api/v1/ai/agent/<id>/status/ до завершения."
        ),
    )
    business_meta = BusinessMetaSerializer(
        allow_null=True,
        required=False,
        help_text=(
            "Структурированные AI-метаданные для enterprise-индикаторов UI. "
            "Присутствует только при context=shop с обнаруженным бизнес-интентом. "
            "Фронтенд должен использовать это поле вместо парсинга coverage/confidence из текста."
        ),
    )


class AIChatView(APIView):
    """
    Контекстный AI-чат.

    Системный промпт собирается по полю `context`:
    `shop` / `wishlist` — AI Shop, `b2b` / `rfq` — B2B-портал,
    `org` — управление организацией, `franchise` / `dashboard` — аналитика сети,
    `general` (или отсутствие поля) — generic-помощник.

    Доступ: все аутентифицированные пользователи, включая B2B-клиентов
    независимо от статуса их организации (активная/неактивная/отсутствует).
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    @extend_schema(
        summary="AI-чат с учётом контекста раздела",
        description=(
            "Чат с AI-ассистентом. Системный промпт и контекстная сводка выбираются "
            "на основе необязательного поля `context`. Без `context` ассистент использует "
            "общий промпт помощника платформы (без вишлиста). "
            "Доступно всем аутентифицированным пользователям. B2B-пользователи получают доступ независимо "
            "от статуса их организации."
        ),
        request=ChatRequestSerializer,
        responses={
            status.HTTP_200_OK: ChatResponseSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Некорректные данные запроса."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_503_SERVICE_UNAVAILABLE: OpenApiResponse(description="LLM-провайдер недоступен."),
        },
        examples=[
            OpenApiExample(
                "Wishlist question",
                value={
                    "message": "Что из моего вишлиста стоит купить первым?",
                    "history": [],
                    "context": "wishlist",
                },
                request_only=True,
            ),
            OpenApiExample(
                "RFQ helper",
                value={
                    "message": "Как сформулировать заявку на 50 ноутбуков?",
                    "history": [],
                    "context": "rfq",
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        # При multipart-запросах (вложение) поле `history` приходит строкой
        # (FormData не умеет вкладывать массивы объектов). Нормализуем JSON
        # → list, чтобы сериализатор увидел обычный ListField.
        data = request.data
        raw_history = data.get("history") if hasattr(data, "get") else None
        if isinstance(raw_history, str):
            import json as _json

            try:
                parsed = _json.loads(raw_history) if raw_history.strip() else []
            except _json.JSONDecodeError:
                return Response(
                    {"history": ["Ожидался JSON-массив сообщений."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            data = {**{k: v for k, v in data.items()}, "history": parsed}
        req_serializer = ChatRequestSerializer(data=data)
        req_serializer.is_valid(raise_exception=True)

        user_message = req_serializer.validated_data["message"]
        history = req_serializer.validated_data.get("history", [])
        context = req_serializer.validated_data.get("context") or None
        session_id_req = req_serializer.validated_data.get("session_id")
        product_id = req_serializer.validated_data.get("product_id") or None

        # --- Персистентная сессия -----------------------------------------
        # Если клиент прислал session_id — загружаем его ChatSession (только
        # если сессия принадлежит текущему пользователю, иначе создаём новую).
        # История из БД полностью заменяет history из тела запроса.
        chat_session: ChatSession | None = None
        db_history: list[dict] = []
        if session_id_req is not None:
            try:
                chat_session = ChatSession.objects.get(session_key=session_id_req, user=request.user)
                db_history = [{"role": m.role, "content": m.content} for m in chat_session.messages.all()]
                # Восстанавливаем product_id из сессии, если фронтенд не прислал его повторно.
                if product_id is None and chat_session.product_id is not None:
                    product_id = chat_session.product_id
            except ChatSession.DoesNotExist:
                chat_session = None  # создадим ниже

        if chat_session is None:
            chat_session = ChatSession.objects.create(
                user=request.user,
                context=context or "",
                product_id=_product_pk_if_exists(product_id),
            )
        else:
            # При продолжении сессии: если клиент передал product_id, обновляем его.
            # Если product_id не передан, используем сохраненный в сессии.
            if product_id is not None:
                fk = _product_pk_if_exists(product_id)
                if chat_session.product_id != fk:
                    chat_session.product_id = fk
                    chat_session.save(update_fields=["product_id", "updated_at"])
            elif chat_session.product_id is not None:
                product_id = chat_session.product_id

        # История для промпта: приоритет у DB-истории (если сессия найдена),
        # иначе — client-side history из тела запроса.
        effective_history = db_history if db_history else history

        # --- Вложение ---------------------------------------------------------
        attachment = request.FILES.get("attachment") if hasattr(request, "FILES") else None
        att_parsed = None
        if attachment is not None:
            try:
                att_parsed = parse_attachment(attachment)
            except AttachmentTooLargeError as exc:
                return Response(
                    {"detail": str(exc)},
                    status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                )
            except UnsupportedFormatError as exc:
                return Response(
                    {"detail": str(exc)},
                    status=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                )

        # --- Системный промпт -------------------------------------------------
        product_block = _get_product_block(product_id) if product_id else ""
        system_prompt = _build_chat_system_prompt(context, request.user, product_block)
        shop_products: list = []
        search_products_called: bool = False

        if att_parsed is not None:
            system_prompt = f"{system_prompt}\n\n{att_parsed.text_block}"

        business_intent = detect_business_intent(user_message) if context == "shop" else None
        semantic_tags = intent_tags(business_intent)
        relationships = intent_relationships(business_intent)
        if context == "shop" and semantic_tags:
            system_prompt = (
                f"{system_prompt}\n\n"
                f"Business intent: {business_intent}\n"
                f"Semantic tags: {', '.join(semantic_tags)}\n"
                f"Business graph relationships: {', '.join(relationships)}\n"
                "Важно: подбирай товары только под бизнес-сценарий, не предлагай случайную consumer electronics."
            )

        # --- Маршрутизация: простой vs сложный вопрос -------------------------
        # Сложные вопросы (аналитика, стратегия, сравнение поставщиков) уходят
        # в мультиагентный пайплайн; простые обрабатываются LLM напрямую.
        is_complex = _classify_chat_message(user_message, context)

        if is_complex:
            from ai_assistant.agents.router import RouterService
            from ai_assistant.models import AgentPipeline
            from ai_assistant.tasks import run_pipeline_task as _run_pipeline_task

            # Обогащаем задачу контекстом: системный промпт, история, вопрос.
            ctx_parts: list[str] = [f"Контекст раздела:\n{system_prompt}"]
            if effective_history:
                history_lines = "\n".join(f"{m['role']}: {m['content'][:300]}" for m in effective_history[-5:])
                ctx_parts.append(f"История диалога:\n{history_lines}")
            ctx_parts.append(f"Вопрос пользователя:\n{user_message}")
            enriched_task = "\n\n".join(ctx_parts)

            pipeline = AgentPipeline.objects.create(
                task=enriched_task,
                status=AgentPipeline.Status.PENDING,
                created_by=request.user,
            )

            router = RouterService()
            try:
                router.start(pipeline, user=request.user, skip_clarify=True)
            except Exception:
                _logger.exception("RouterService.start failed for chat pipeline %s", pipeline.pk)
                pipeline.status = AgentPipeline.Status.FAILED
                pipeline.save(update_fields=["status"])

            _run_pipeline_task.delay(pipeline.pk)

            placeholder = "🔍 Запускаю глубокий анализ... Результат появится через несколько секунд."
            ChatMessage.objects.create(
                session=chat_session,
                role=ChatMessage.Role.USER,
                content=user_message,
                was_complex=True,
            )
            assistant_msg_pipeline = ChatMessage.objects.create(
                session=chat_session,
                role=ChatMessage.Role.ASSISTANT,
                content=placeholder,
                was_complex=True,
            )
            chat_session.save(update_fields=["updated_at"])
            _trim_session_messages(chat_session, app_settings.chat_session_max_messages)

            session_uuid_pipeline = str(chat_session.session_key)
            return Response(
                {
                    "pipeline_id": pipeline.pk,
                    "status": "running",
                    "answer": placeholder,
                    "reply": placeholder,
                    "products": [],
                    "session_id": session_uuid_pipeline,
                    "session_key": session_uuid_pipeline,
                    "provider": "pipeline",
                    "latency_ms": 0,
                    "message_id": assistant_msg_pipeline.pk,
                },
                status=status.HTTP_202_ACCEPTED,
            )

        shop_catalog_gap = False
        if context == "shop":
            # --- Предпроверка: векторный поиск для карточек товаров ----------
            # Поисковый компонент запускается первым, чтобы понять, есть ли результаты каталога.
            # Если каталог пуст по этому запросу -> детерминированный fallback
            # без LLM-вызова, чтобы не тратить токены, когда каталогу нечего сказать.
            # Исключение: если передан конкретный product_id, данные товара уже есть
            # в system prompt, поэтому fallback пропускаем.
            shop_products = retrieve_products(
                user_message,
                semantic_tags=semantic_tags,
                strict_vertical=bool(business_intent),
            )
            bundle = _build_bundle(shop_products, semantic_tags) if business_intent else None
            critique = _critic_bundle(bundle, semantic_tags) if business_intent and bundle else None

            if business_intent and critique and critique.get("status") == "revise":
                revised_products = retrieve_products(
                    user_message,
                    semantic_tags=semantic_tags,
                    strict_vertical=True,
                    top_k=8,
                )
                revised_bundle = _build_bundle(revised_products, semantic_tags)
                revised_critique = _critic_bundle(revised_bundle, semantic_tags)
                if revised_bundle.get("items"):
                    shop_products = revised_bundle["items"]
                    bundle = revised_bundle
                    critique = revised_critique
            if business_intent and critique and critique.get("status") == "reject":
                revised_products = retrieve_products(
                    user_message,
                    semantic_tags=semantic_tags,
                    strict_vertical=True,
                    top_k=6,
                )
                bundle = _build_bundle(revised_products, semantic_tags)
                critique = _critic_bundle(bundle, semantic_tags) if bundle else critique
                shop_products = bundle.get("items", [])

            if not shop_products and not product_id:
                shop_catalog_gap = True
                if business_intent:
                    system_prompt = (
                        f"{system_prompt}\n\n"
                        "Каталог не дал точных бизнес-совпадений по сценарию. "
                        "Запрещено подменять нерелевантной consumer electronics. "
                        "Сформируй практичный операционный план запуска для российского рынка: "
                        "комплект по ролям, RFQ-шаги, уточняющие вопросы (площадь, бюджет, город), "
                        "и безопасные допущения вместо отказа."
                    )
                else:
                    system_prompt = (
                        f"{system_prompt}\n\n"
                        "Если каталог не дал совпадений, не отказывай пользователю. "
                        "Дай адекватный ответ по задаче: 2-3 варианта решения, что уточнить, "
                        "и как продолжить через RFQ/закупку."
                    )

            # В каталоге есть результаты -> добавляем схемы инструментов для LLM.
            system_prompt = f"{system_prompt}\n\n{TOOLS_PROMPT_BLOCK}"

        # --- Собираем исходные сообщения ------------------------------------
        messages: list[dict] = [{"role": "system", "content": system_prompt}]
        for h in effective_history[-10:]:
            messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": user_message})

        try:
            provider = get_llm_provider()
            t_start = time.monotonic()

            if context == "shop":
                # --- Цикл tool calling по схеме ------------------------------
                # Модель получает схемы инструментов в system prompt и решает,
                # какие инструменты вызвать, возвращая JSON {"tool_call": {...}}.
                # Мы парсим ответ, выполняем выбранный инструмент, добавляем
                # структурированный результат и продолжаем до текстового ответа.
                llm_response, messages, _search_products_called = _run_shop_tool_loop(provider, messages)
                search_products_called = _search_products_called
            else:
                llm_response = provider.chat(messages)

            latency_ms = int((time.monotonic() - t_start) * 1000)
        except RetryExhaustedError as exc:
            _logger.error(
                "Chat LLM exhausted retries: %d attempt(s), last error: %s",
                exc.attempts_made,
                exc.last_error,
            )
            err_body: dict = {"detail": "AI-сервис временно недоступен. Попробуйте позже."}
            if app_settings.debug or app_settings.environment != "prod":
                err_body["retry_info"] = {
                    "attempts_made": exc.attempts_made,
                    "last_error": str(exc.last_error),
                }
            return Response(err_body, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except Exception:
            _logger.exception("Chat LLM call failed")
            return Response(
                {"detail": "AI-сервис временно недоступен. Попробуйте позже."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # --- Сохраняем сообщения в сессии ------------------------------------
        ChatMessage.objects.create(
            session=chat_session,
            role=ChatMessage.Role.USER,
            content=user_message,
            was_complex=False,
        )
        assistant_msg = ChatMessage.objects.create(
            session=chat_session,
            role=ChatMessage.Role.ASSISTANT,
            content=llm_response.content,
            was_complex=False,
        )
        # Обновляем updated_at на сессии.
        chat_session.save(update_fields=["updated_at"])
        _trim_session_messages(chat_session, app_settings.chat_session_max_messages)

        # --- Логирование AIInteraction ----------------------------------------
        ai_session_id = f"chat-{context}" if context else "chat"
        AIInteraction.objects.create(
            provider=app_settings.ai_provider,
            input_messages=redact_for_log(
                [
                    *messages,
                    {
                        "role": "system",
                        "content": (
                            f"business_intent={business_intent or 'none'}; "
                            f"semantic_tags={','.join(semantic_tags)}"
                        ),
                    },
                ]
            ),
            output=llm_response.content,
            tokens_input=llm_response.tokens_input,
            tokens_output=llm_response.tokens_output,
            cost_usd=llm_response.cost_usd,
            latency_ms=latency_ms,
            user=request.user,
            session_id=ai_session_id,
        )

        # Показываем карточки товаров только если:
        # (а) LLM явно вызвал search_products во время tool-calling loop, или
        # (б) есть business_intent и bundle прошёл критику (осознанная закупка).
        # Обычные вопросы («расскажи об этом», «что это такое») не должны
        # тянуть беспорядочный набор из ретривера.
        _show_cards = search_products_called or (
            business_intent is not None
            and bundle is not None
            and bundle.get("items")
            and critique is not None
            and critique.get("status") != "reject"
        )
        product_cards = [
            {
                "id": p.pk,
                "name": p.name,
                "price": str(p.price),
                "currency": p.currency,
                "stock": p.stock,
                "brand": p.brand or "",
                "category": p.category.name if p.category else "",
                "description": (p.description or "")[:200],
            }
            for p in shop_products
        ] if _show_cards else []

        session_uuid = str(chat_session.session_key)
        answer_text = llm_response.content

        # --- Build structured business_meta for enterprise UI indicators ------
        business_meta: dict | None = None
        if context == "shop" and business_intent and bundle and bundle.get("items") and critique:
            answer_text = f"{answer_text}{_bundle_summary_text(business_intent, critique, bundle, user_message)}"
            _coverage = inventory_coverage(business_intent, tuple(bundle.get("tags_covered", [])))
            _completeness = bundle_completeness(business_intent, tuple(bundle.get("tags_covered", [])))
            _tier = choose_bundle_tier(user_message)
            _kit = select_starter_kit(business_intent, tier=_tier)
            _confidence = (
                "high" if _coverage.coverage_score >= 0.7
                else "medium" if _coverage.coverage_score >= 0.4
                else "low"
            )
            business_meta = {
                "detected_vertical": business_intent,
                "scenario_name": str(_kit.get("title")) if isinstance(_kit, dict) else business_intent,
                "confidence_level": _confidence,
                "coverage_score": _coverage.coverage_score,
                "available_domains": list(_coverage.available_domains),
                "missing_domains": list(_coverage.missing_domains),
                "strict_vertical": True,
                "critic_status": critique.get("status", "unknown"),
                "revision_attempted": critique.get("status") in {"revise", "reject"},
                "procurement_ready": _coverage.coverage_score >= 0.5,
                "rfq_recommended": True,
                "honesty_notice": honesty_notice(business_intent, _coverage),
            }
        elif context == "shop" and shop_catalog_gap:
            answer_text = (
                f"{answer_text}\n\n"
                "AI orchestration stages:\n"
                "1) Анализ запроса\n"
                "2) Построение операционного сценария\n"
                "3) Черновой инфраструктурный план\n"
                "4) Уточнение параметров для RFQ\n"
                "5) Подготовка следующего шага в закупке"
            )
            if business_intent:
                gap_coverage = inventory_coverage(business_intent, ())
                answer_text = (
                    f"{answer_text}\n\n"
                    f"Покрытие инвентаря: {int(gap_coverage.coverage_score * 100)}%.\n"
                    f"{honesty_notice(business_intent, gap_coverage)}"
                )
                business_meta = {
                    "detected_vertical": business_intent,
                    "scenario_name": business_intent,
                    "confidence_level": "low",
                    "coverage_score": gap_coverage.coverage_score,
                    "available_domains": list(gap_coverage.available_domains),
                    "missing_domains": list(gap_coverage.missing_domains),
                    "strict_vertical": True,
                    "critic_status": "gap",
                    "revision_attempted": False,
                    "procurement_ready": False,
                    "rfq_recommended": True,
                    "honesty_notice": honesty_notice(business_intent, gap_coverage),
                }

        return Response(
            {
                "answer": answer_text,
                "reply": answer_text,  # обратная совместимость
                "products": product_cards,
                "session_id": session_uuid,
                "session_key": session_uuid,  # обратная совместимость
                "provider": app_settings.ai_provider,
                "latency_ms": latency_ms,
                "attachment": attachment_meta(att_parsed),
                "message_id": assistant_msg.pk,
                "business_meta": business_meta,
            }
        )


class ChatFeedbackSerializer(serializers.Serializer):
    message_id = serializers.IntegerField(help_text="ID сообщения ассистента (из поля message_id ответа чата).")
    vote = serializers.ChoiceField(
        choices=["up", "down"],
        help_text="'up' — полезно, 'down' — не полезно.",
    )
    expected_pipeline = serializers.BooleanField(
        required=False,
        allow_null=True,
        default=None,
        help_text="True = ожидал глубокий анализ; False = ожидал быстрый ответ; null = не указывать.",
    )


class AIChatFeedbackView(APIView):
    """
    POST /api/v1/ai/chat/feedback/

    Сохраняет обратную связь пользователя (👍/👎) на конкретное сообщение ассистента.
    Также принимает необязательное поле ``expected_pipeline``, которое позволяет
    логировать мисклассификации (пользователь ожидал быстрый/медленный ответ).

    Доступ: все аутентифицированные пользователи.
    Пользователь может оценить только сообщения из своих сессий.
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Оценка сообщения ассистента (лайк/дизлайк)",
        request=ChatFeedbackSerializer,
        responses={
            status.HTTP_201_CREATED: OpenApiResponse(description="Оценка сохранена."),
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Некорректные данные или сообщение уже оценено."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Сообщение не принадлежит текущему пользователю."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Сообщение не найдено."),
        },
    )
    def post(self, request: Request) -> Response:
        ser = ChatFeedbackSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        message_id = ser.validated_data["message_id"]
        vote = ser.validated_data["vote"]
        expected_pipeline = ser.validated_data.get("expected_pipeline")

        try:
            msg = ChatMessage.objects.select_related("session").get(pk=message_id)
        except ChatMessage.DoesNotExist:
            return Response({"detail": "Сообщение не найдено."}, status=status.HTTP_404_NOT_FOUND)

        if msg.session.user_id != request.user.pk:
            return Response({"detail": "Нет доступа к этому сообщению."}, status=status.HTTP_403_FORBIDDEN)

        if msg.role != ChatMessage.Role.ASSISTANT:
            return Response(
                {"detail": "Оценить можно только сообщение ассистента."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        feedback, created = ChatMessageFeedback.objects.get_or_create(
            message=msg,
            defaults={
                "vote": vote,
                "expected_pipeline": expected_pipeline,
                "context": msg.session.context,
                "was_complex": msg.was_complex,
            },
        )
        if not created:
            feedback.vote = vote
            feedback.expected_pipeline = expected_pipeline
            feedback.save(update_fields=["vote", "expected_pipeline"])

        return Response(
            {
                "message_id": msg.pk,
                "vote": feedback.vote,
                "expected_pipeline": feedback.expected_pipeline,
                "context": feedback.context,
                "was_complex": feedback.was_complex,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class AIChatSessionsView(APIView):
    """
    GET /api/v1/ai/sessions/

    Возвращает список чат-сессий текущего пользователя,
    отсортированных по дате последнего обновления (новые — первыми).
    Максимум 20 сессий.

    Доступ: все аутентифицированные пользователи, включая B2B-клиентов
    независимо от статуса их организации (активная/неактивная/отсутствует).
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        operation_id="ai_chat_sessions_list",
        summary="Список чат-сессий пользователя",
        description=(
            "Возвращает чат-сессии текущего пользователя, отсортированные по дате последнего обновления "
            "(новые — первыми), не более 20 сессий. "
            "Доступно всем аутентифицированным пользователям. B2B-пользователи получают доступ независимо "
            "от статуса их организации."
        ),
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Список сессий с мета-данными."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
        },
    )
    def get(self, request: Request) -> Response:
        sessions = (
            ChatSession.objects.filter(user=request.user).prefetch_related("messages").order_by("-updated_at")[:20]
        )
        data = [
            {
                "session_id": str(s.session_key),
                "context": s.context,
                "created_at": s.created_at.isoformat(),
                "updated_at": s.updated_at.isoformat(),
                "message_count": s.messages.count(),
            }
            for s in sessions
        ]
        return Response(data)


class AIChatSessionDetailView(APIView):
    """
    GET  /api/v1/ai/sessions/{session_id}/ — загрузить сессию + её сообщения.
    DELETE /api/v1/ai/sessions/{session_id}/ — удалить сессию и все её сообщения.

    Доступ: только владелец сессии.
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    def _get_session(self, session_id: str, user) -> ChatSession:
        try:
            return ChatSession.objects.prefetch_related("messages").get(session_key=session_id, user=user)
        except (ChatSession.DoesNotExist, ValueError):
            from rest_framework.exceptions import NotFound

            raise NotFound("Сессия не найдена.")

    @extend_schema(
        operation_id="ai_chat_sessions_retrieve",
        summary="Получить сессию с сообщениями",
        description="Возвращает метаданные сессии и все её сообщения (role + content).",
        responses={
            status.HTTP_200_OK: OpenApiResponse(description="Сессия с сообщениями."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Сессия не найдена."),
        },
    )
    def get(self, request: Request, session_id: str) -> Response:
        session = self._get_session(session_id, request.user)
        messages = [
            {
                "role": m.role,
                "content": m.content,
                "created_at": m.created_at.isoformat() if hasattr(m, "created_at") else None,
                "message_id": m.pk,
            }
            for m in session.messages.all().order_by("pk")
        ]
        return Response(
            {
                "session_id": str(session.session_key),
                "context": session.context,
                "created_at": session.created_at.isoformat(),
                "updated_at": session.updated_at.isoformat(),
                "message_count": len(messages),
                "messages": messages,
            }
        )

    @extend_schema(
        summary="Удалить сессию",
        description="Удаляет сессию и все связанные сообщения.",
        responses={
            status.HTTP_204_NO_CONTENT: OpenApiResponse(description="Сессия удалена."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Сессия не найдена."),
        },
    )
    def delete(self, request: Request, session_id: str) -> Response:
        session = self._get_session(session_id, request.user)
        session.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
