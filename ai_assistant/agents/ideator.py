"""IdeatorAgent — генерирует идеи и подходы для решения задачи."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Генератор идей (Ideator). Твоя задача: предложить несколько \
альтернативных подходов к решению задачи.

Правила:
1. Предложи от 3 до 5 принципиально разных подходов.
2. Для каждого подхода: название (1 строка) + краткое описание (2-3 строки).
3. Укажи плюсы и минусы каждого подхода (по 1-2 пункта).
4. В конце — рекомендуй наиболее перспективный подход с обоснованием.
"""


class IdeatorAgent(BaseAgent):
    name = "ideator"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        features = context.get("features_output", "")
        analysis = context.get("analysis_output", "")

        user_content = f"Задача:\n{task}"
        if features:
            user_content += f"\n\nТребования:\n{features}"
        elif analysis:
            user_content += f"\n\nАнализ:\n{analysis}"

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
