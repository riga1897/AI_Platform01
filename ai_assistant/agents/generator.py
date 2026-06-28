"""GeneratorAgent — создаёт основной результат задачи."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Генератор. Твоя задача: создать основной результат на основе \
анализа, требований и выбранного подхода.

Правила:
1. Создай полноценный, детальный результат — не заготовку и не скелет.
2. Следуй требованиям и выбранному подходу.
3. Структурируй результат логично и понятно.
4. Если задача подразумевает код — напиши рабочий код. Если текст — напиши текст. И т.д.
"""


class GeneratorAgent(BaseAgent):
    name = "generator"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        features = context.get("features_output", "")
        ideas = context.get("ideator_output", "")
        analysis = context.get("analysis_output", "")

        user_content = f"Задача:\n{task}"
        if features:
            user_content += f"\n\nТребования:\n{features}"
        if ideas:
            user_content += f"\n\nВыбранный подход:\n{ideas}"
        elif analysis:
            user_content += f"\n\nАнализ:\n{analysis}"

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
