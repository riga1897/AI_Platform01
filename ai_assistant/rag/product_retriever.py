"""
Ретривер товаров по эмбеддингам (AI Shop RAG).

``retrieve_products(query, top_k)`` ищет товары через pgvector CosineDistance
по таблице ``ProductEmbedding``.  Если эмбеддингов нет — graceful fallback
на текстовый поиск по ``Product.name`` + ``Product.description``.

``build_product_context(query)`` возвращает готовый текстовый блок для
подмешивания в system-prompt AI Shop чата.
"""

from __future__ import annotations

import logging

from django.db.models import Q

_logger = logging.getLogger(__name__)

_MAX_FALLBACK = 10
_DEFAULT_TOP_K = 5
_MIN_STRICT_CONFIDENCE = 0.34

_HARD_EXCLUDE_TOKENS: tuple[str, ...] = (
    "smartwatch",
    "смарт-часы",
    "fitness",
    "фитнес",
    "gaming",
    "геймер",
    "headset",
    "гарнитур",
    "наушник",
    "playstation",
    "xbox",
)


def retrieve_products(
    query: str,
    top_k: int = _DEFAULT_TOP_K,
    semantic_tags: tuple[str, ...] = (),
    strict_vertical: bool = False,
) -> list:
    """
    Найти релевантные товары по векторному запросу.

    Возвращает список ``Product`` (не более ``top_k``).
    При отсутствии эмбеддингов — текстовый поиск по name/description.
    """
    from network.models import Product

    from ai_assistant.models import ProductEmbedding

    if not query or not query.strip():
        return []

    if not ProductEmbedding.objects.exists():
        _logger.debug("ProductEmbedding table empty — using text fallback")
        return _text_fallback(query, top_k, semantic_tags=semantic_tags, strict_vertical=strict_vertical)

    try:
        from ai_assistant.providers.embeddings import get_embedding_provider
        from pgvector.django import CosineDistance

        provider = get_embedding_provider()
        enriched_query = " ".join([query.strip(), *semantic_tags]).strip()
        [vec] = provider.embed([enriched_query]).vectors

        product_ids = list(
            ProductEmbedding.objects.annotate(
                distance=CosineDistance("embedding", vec)
            )
            .order_by("distance")[:top_k]
            .values_list("product_id", flat=True)
        )
        if not product_ids:
            return []
        products = list(
            Product.objects.filter(pk__in=product_ids)
            .select_related("category", "network_node")
        )
        id_order = {pid: idx for idx, pid in enumerate(product_ids)}
        products.sort(key=lambda p: id_order.get(p.pk, 999))
        return _post_filter_products(products, semantic_tags=semantic_tags, strict_vertical=strict_vertical, top_k=top_k)
    except Exception:
        _logger.exception("Vector search failed — using text fallback")
        return _text_fallback(query, top_k, semantic_tags=semantic_tags, strict_vertical=strict_vertical)


def _text_fallback(query: str, top_k: int, semantic_tags: tuple[str, ...], strict_vertical: bool) -> list:
    from network.models import Product

    products = list(
        Product.objects.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        )
        .select_related("category", "network_node")
        .filter(stock__gt=0)[:top_k]
    )
    return _post_filter_products(products, semantic_tags=semantic_tags, strict_vertical=strict_vertical, top_k=top_k)


def _post_filter_products(products: list, semantic_tags: tuple[str, ...], strict_vertical: bool, top_k: int) -> list:
    if not products:
        return []
    if not semantic_tags:
        return products[:top_k]

    tags_lower = tuple(tag.lower() for tag in semantic_tags)
    scored: list[tuple[int, object]] = []
    for product in products:
        haystack = f"{product.name} {product.description or ''} {product.sku or ''}".lower()
        if strict_vertical and any(token in haystack for token in _HARD_EXCLUDE_TOKENS):
            continue
        score = sum(1 for tag in tags_lower if tag in haystack)
        confidence = score / max(1, len(tags_lower))
        if strict_vertical and (score == 0 or confidence < _MIN_STRICT_CONFIDENCE):
            continue
        scored.append((score, product))

    if not scored:
        return []
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [product for _, product in scored[:top_k]]


def build_product_context(query: str, top_k: int = _DEFAULT_TOP_K) -> str:
    """
    Собрать текстовый блок с найденными товарами для system-prompt.

    Возвращает пустую строку, если ничего не найдено.
    """
    products = retrieve_products(query, top_k=top_k)
    if not products:
        return ""
    lines = ["Найденные товары из каталога AI Shop:"]
    for p in products:
        cat = f" | категория: {p.category.name}" if p.category else ""
        stock_str = f"в наличии: {p.stock} шт." if p.stock > 0 else "нет в наличии"
        desc_snippet = f" | {p.description[:120]}…" if p.description else ""
        lines.append(
            f"- [{p.id}] {p.name} ({p.brand or p.model}) | {p.price} {p.currency}"
            f" | {stock_str}{cat}{desc_snippet}"
        )
    return "\n".join(lines)
