"""ImproverAgent — улучшает результат на основе критики."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Улучшатель (Improver). Твоя задача: переработать результат, \
устранив все замечания критика.

Правила:
1. Исправь ВСЕ критические и важные проблемы, отмеченные критиком.
2. Улучши незначительные моменты, если это не усложняет результат.
3. Сохрани сильные стороны оригинала.
4. Верни полный улучшенный результат, а не только изменённые части.
"""


class ImproverAgent(BaseAgent):
    name = "improver"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        generated = context.get("generator_output", "")
        critique = context.get("critic_output", "")

        user_content = f"Задача:\n{task}"
        if generated:
            user_content += f"\n\nИсходный результат:\n{generated}"
        if critique:
            user_content += f"\n\nЗамечания критика:\n{critique}"

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
