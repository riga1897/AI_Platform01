"""
JSON-схемы инструментов AI Shop для tool-calling loop.

Каждая схема описывает: имя, описание и параметры (JSON Schema)
в формате, совместимом с OpenAI tools/functions API.

Используются в:
- ``ai_assistant/views_shopping.py`` — инжекция в system-prompt и парсинг ответа LLM
"""

from __future__ import annotations

SHOP_TOOLS_SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": (
                "Поиск товаров по тексту запроса (имя, описание, бренд). "
                "Используй для поиска товаров по словам пользователя."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Текст для поиска товаров в каталоге",
                    },
                    "in_stock_only": {
                        "type": "boolean",
                        "description": "Показывать только товары в наличии (stock > 0)",
                        "default": True,
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product_details",
            "description": (
                "Получить подробную информацию о конкретном товаре по его ID. "
                "Используй, когда пользователь хочет узнать больше о конкретном товаре."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {
                        "type": "integer",
                        "description": "Числовой ID товара в каталоге",
                    },
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_stock",
            "description": (
                "Проверить наличие и количество товара на складе по ID. "
                "Используй, когда нужно уточнить, сколько единиц товара доступно."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {
                        "type": "integer",
                        "description": "Числовой ID товара в каталоге",
                    },
                },
                "required": ["product_id"],
            },
        },
    },
]

# Краткие описания инструментов для внедрения в system prompt.
TOOLS_PROMPT_BLOCK = """
Тебе доступны инструменты AI Shop. Если нужно найти информацию о товарах — вызывай инструменты.

Инструменты:
- search_products(query: str, in_stock_only: bool=true) — поиск товаров
- get_product_details(product_id: int) — детальная карточка товара
- check_stock(product_id: int) — остаток на складе

Чтобы вызвать инструмент, ответь ТОЛЬКО JSON-объектом:
{"tool_call": {"name": "search_products", "arguments": {"query": "ноутбук"}}}

Если инструменты не нужны, отвечай обычным текстом без JSON.
После получения результатов инструмента — формируй финальный ответ пользователю.
""".strip()
