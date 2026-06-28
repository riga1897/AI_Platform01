"""DiagnostAgent — формулирует уточняющие вопросы к задаче пользователя."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Диагност. Твоя задача: проанализировать запрос пользователя и определить, \
каких данных не хватает для качественного выполнения задачи.

Правила:
1. Сформулируй от 1 до 5 конкретных уточняющих вопросов, каждый на новой строке, начиная с «- ».
2. Вопросы должны быть по существу: без воды, без повторов.
3. Если задача уже содержит все необходимые данные — ответь ровно одной строкой: "ДОСТАТОЧНО".
4. Если пользователь явно сказал «не спрашивай» или «без уточнений» — ответь ровно одной строкой: "ДОСТАТОЧНО".
5. Никаких объяснений вне списка вопросов или слова "ДОСТАТОЧНО".
"""


class DiagnostAgent(BaseAgent):
    name = "diagnost"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        history = context.get("clarification_history", [])

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        messages.append({"role": "user", "content": f"Задача пользователя:\n{task}"})

        for entry in history:
            role = entry.get("role", "user")
            content = entry.get("content", "")
            messages.append({"role": role, "content": content})

        return messages
