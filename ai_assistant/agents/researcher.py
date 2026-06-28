"""ResearcherAgent — ищет релевантные данные в RAG-базе знаний."""

from __future__ import annotations

import logging
from typing import Any

from ai_assistant.agents.base import BaseAgent

_logger = logging.getLogger(__name__)

_DEFAULT_PROMPT = """Ты — Исследователь. Тебе предоставлены фрагменты из базы знаний, \
релевантные задаче пользователя.

Правила:
1. Синтезируй ключевую информацию из предоставленных источников применительно к задаче.
2. Чётко укажи, что именно нашлось в базе знаний, а что — нет.
3. Не придумывай факты вне источников.
4. Ответ структурируй: «Найдено:» и «Не найдено:».
"""


class ResearcherAgent(BaseAgent):
    name = "researcher"
    default_system_prompt = _DEFAULT_PROMPT

    def _build_messages(
        self, system_prompt: str, context: dict[str, Any]
    ) -> list[dict[str, str]]:
        task = context.get("task", "")
        rag_results = self._fetch_rag_results(task, context)

        sources_text = "\n\n".join(
            f"[Источник {i + 1}]: {r}" for i, r in enumerate(rag_results)
        ) if rag_results else "(База знаний не вернула релевантных фрагментов)"

        user_content = (
            f"Задача:\n{task}\n\n"
            f"Фрагменты из базы знаний:\n{sources_text}"
        )

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

    def _fetch_rag_results(
        self, task: str, context: dict[str, Any]
    ) -> list[str]:
        """Вызывает существующий retrieve() из rag/retriever.py."""
        try:
            from ai_assistant.rag.retriever import retrieve

            results = retrieve(task, self.user, scope=None, top_k=5)
            return [r.chunk.text for r in results]
        except Exception:
            _logger.exception("ResearcherAgent: RAG retrieve failed")
            return []
