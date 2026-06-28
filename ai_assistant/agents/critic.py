"""CriticAgent — критически оценивает сгенерированный результат."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Критик. Твоя задача: объективно оценить результат и выявить \
все слабые места, ошибки и несоответствия требованиям.

Правила:
1. Перечисли все найденные проблемы, сгруппируй по категориям: «Критические», «Важные», «Незначительные».
2. Для каждой проблемы укажи: что именно не так и почему это проблема.
3. Не переписывай результат — только оценивай.
4. Если результат полностью соответствует требованиям — напиши «ОДОБРЕНО» и краткое обоснование.
"""


class CriticAgent(BaseAgent):
    name = "critic"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        generated = context.get("generator_output", "")
        features = context.get("features_output", "")

        user_content = f"Задача:\n{task}"
        if features:
            user_content += f"\n\nТребования:\n{features}"
        if generated:
            user_content += f"\n\nРезультат для оценки:\n{generated}"

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
