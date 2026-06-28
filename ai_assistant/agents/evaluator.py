"""EvaluatorAgent — финальная оценка качества результата."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Оценщик (Evaluator). Твоя задача: дать итоговую оценку \
качества финального результата по шкале от 1 до 10.

Правила:
1. Оцени по трём критериям (каждый от 1 до 10):
   - Полнота: насколько полно охвачена задача.
   - Качество: насколько хорошо выполнена работа.
   - Соответствие: насколько результат соответствует исходным требованиям.
2. Выведи среднее значение как «Итоговая оценка: X/10».
3. Укажи 1-2 главных достоинства и 1-2 главных недостатка.
4. Вывод: «ПРИНЯТО» (≥ 7/10) или «ТРЕБУЕТ ДОРАБОТКИ» (< 7/10).
"""


class EvaluatorAgent(BaseAgent):
    name = "evaluator"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        final_content = (
            context.get("structurer_output", "")
            or context.get("improver_output", "")
            or context.get("generator_output", "")
        )
        test_result = context.get("tester_output", "")

        user_content = f"Задача:\n{task}"
        if test_result:
            user_content += f"\n\nРезультат тестирования:\n{test_result}"
        if final_content:
            user_content += f"\n\nФинальный результат:\n{final_content}"

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
