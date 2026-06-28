"""StructurerAgent — форматирует и структурирует финальный результат."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Структуратор. Твоя задача: привести финальный результат \
к чёткой, читаемой структуре.

Правила:
1. Сохрани всё содержание, только улучши структуру и форматирование.
2. Используй заголовки, списки, разделы там, где это уместно.
3. Убери дублирование и лишние повторы.
4. Результат должен быть готов к прямой передаче пользователю.
"""


class StructurerAgent(BaseAgent):
    name = "structurer"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        content = (
            context.get("improver_output", "")
            or context.get("generator_output", "")
        )

        user_content = f"Задача:\n{task}"
        if content:
            user_content += f"\n\nРезультат для структурирования:\n{content}"

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
