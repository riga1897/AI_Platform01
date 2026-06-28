"""RequirementAuditorAgent — проверяет достаточность собранных данных."""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent

_DEFAULT_PROMPT = """Ты — Аудитор требований. Твоя задача: определить, достаточно ли данных \
для перехода к выполнению задачи после серии уточняющих вопросов.

Правила:
1. Проанализируй исходную задачу и историю уточнений (вопросы + ответы пользователя).
2. Если данных достаточно — ответь ровно одной строкой: "ДОСТАТОЧНО".
3. Если данных всё ещё не хватает — ответь ровно одной строкой: "НЕДОСТАТОЧНО".
4. Никаких объяснений, только одно из двух слов.
"""


class RequirementAuditorAgent(BaseAgent):
    name = "requirement_auditor"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        history = context.get("clarification_history", [])

        history_text = "\n".join(
            f"[{e.get('role', 'user').upper()}]: {e.get('content', '')}"
            for e in history
        )

        user_content = (
            f"Исходная задача:\n{task}\n\n"
            f"История уточнений:\n{history_text or '(нет)'}"
        )

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
