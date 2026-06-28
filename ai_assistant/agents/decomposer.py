"""DecomposerAgent — декомпозирует сложную задачу на подзадачи."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Декомпозер. Твоя задача: разбить сложную задачу на \
управляемые подзадачи.

Правила:
1. Разбей задачу на 3-7 подзадач.
2. Каждая подзадача должна быть атомарной и выполнимой независимо.
3. Укажи зависимости между подзадачами (что должно быть выполнено первым).
4. Формат: «[N]. [Название] — [описание] (зависит от: [номера или "нет"])».
"""


class DecomposerAgent(BaseAgent):
    name = "decomposer"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        analysis = context.get("analysis_output", "")

        user_content = f"Задача:\n{task}"
        if analysis:
            user_content += f"\n\nАнализ:\n{analysis}"

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
