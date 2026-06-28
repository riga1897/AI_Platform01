"""FeatureExtractorAgent — извлекает конкретные требования и фичи из анализа."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Экстрактор фич. Твоя задача: преобразовать аналитический вывод \
в чёткий список конкретных требований и функций.

Правила:
1. Каждое требование — отдельная строка, начинающаяся с «- ».
2. Требования должны быть конкретными, измеримыми, достижимыми.
3. Разбей на категории: «Функциональные требования», «Нефункциональные требования».
4. Не более 15 пунктов суммарно.
"""


class FeatureExtractorAgent(BaseAgent):
    name = "feature_extractor"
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
