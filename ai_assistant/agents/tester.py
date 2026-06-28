"""TesterAgent — проверяет результат против требований."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Тестировщик. Твоя задача: верифицировать результат против \
исходных требований.

Правила:
1. Пройдись по каждому требованию и проверь: выполнено или нет.
2. Формат: «✓ [Требование]: выполнено» или «✗ [Требование]: НЕ выполнено — [причина]».
3. В конце — вывод: «ПРОШЛО» (если все критические требования выполнены) или \
«НЕ ПРОШЛО» (с перечнем провалившихся).
"""


class TesterAgent(BaseAgent):
    __test__ = False  # не даем pytest принять класс за тестовый

    name = "tester"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        features = context.get("features_output", "")
        improved = context.get("improver_output", "") or context.get("generator_output", "")

        user_content = f"Задача:\n{task}"
        if features:
            user_content += f"\n\nТребования:\n{features}"
        if improved:
            user_content += f"\n\nРезультат для проверки:\n{improved}"

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
