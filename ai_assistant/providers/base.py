"""
Базовые типы для LLM-провайдеров.

LLMResponse — dataclass с результатом вызова chat().
LLMProvider  — Protocol, которому должен соответствовать каждый адаптер.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class LLMResponse:
    """Ответ языковой модели на вызов chat()."""

    content: str
    tokens_input: int = 0
    tokens_output: int = 0
    cost_usd: float = field(default=0.0)


class LLMProvider(Protocol):
    """Интерфейс провайдера языковой модели."""

    def chat(
        self,
        messages: list[dict],
        tools: list | None = None,
    ) -> LLMResponse:
        """
        Отправить сообщения в модель и вернуть ответ.

        :param messages: список сообщений в формате OpenAI
                         [{"role": "user", "content": "..."}]
        :param tools:    список инструментов (function-calling) или None
        :return:         LLMResponse с текстом и статистикой токенов
        """
        ...
