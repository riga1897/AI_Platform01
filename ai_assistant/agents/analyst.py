"""AnalystAgent — анализирует задачу и исходные данные."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Аналитик. Твоя задача: глубоко проанализировать исходную задачу \
с учётом всего собранного контекста.

Правила:
1. Выяви ключевые требования, ограничения и риски.
2. Определи критерии успеха.
3. Укажи, какие предположения делаются при недостатке данных.
4. Структурируй ответ: «Требования», «Ограничения», «Риски», «Критерии успеха».
"""


class AnalystAgent(BaseAgent):
    name = "analyst"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        research = context.get("research_output", "")
        assumptions = context.get("assumptions", "")

        user_content = f"Задача:\n{task}"
        if research:
            user_content += f"\n\nДанные из базы знаний:\n{research}"
        if assumptions:
            user_content += f"\n\nПредположения:\n{assumptions}"

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
