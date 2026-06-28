"""
Базовый класс для всех специализированных агентов.

BaseAgent.run(context) -> str:
  1. Загружает системный промпт из SystemInstruction (scope=agent_<name>)
     или использует встроенный fallback.
  2. Собирает сообщения и вызывает get_llm_provider().chat().
  3. Логирует вызов в AIInteraction.
  4. Возвращает текстовый результат.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import Any

from ai_assistant.models import AIInteraction
from ai_assistant.providers.factory import get_llm_provider
from electronics_network.config import app_settings

_logger = logging.getLogger(__name__)


class EmptyLLMResponseError(RuntimeError):
    """Raised when the LLM provider returns an empty or whitespace-only response."""


class BaseAgent(ABC):
    """Абстрактный базовый класс для всех агентов мультиагентной системы."""

    name: str = ""
    default_system_prompt: str = ""

    def __init__(self, user: Any = None, pipeline_id: int | None = None) -> None:
        self.user = user
        self.pipeline_id = pipeline_id

    def _get_system_prompt(self) -> str:
        """Загружает системный промпт из SystemInstruction или возвращает fallback."""
        scope = f"agent_{self.name}"
        try:
            from ai_assistant.models import SystemInstruction

            instruction = SystemInstruction.objects.filter(scope=scope, is_active=True).first()
            if instruction and instruction.text.strip():
                return instruction.text.strip()
        except Exception:
            _logger.debug("Could not load SystemInstruction for scope=%s", scope)
        return self.default_system_prompt

    def run(self, context: dict[str, Any]) -> str:
        """
        Выполнить агента с заданным контекстом.

        context — словарь с произвольными данными (task, history, previous_output и т.д.).
        Возвращает строку с результатом агента.

        При получении пустого ответа от LLM автоматически повторяет запрос до
        app_settings.agent_max_retries раз с экспоненциальной паузой.
        """
        system_prompt = self._get_system_prompt()
        messages = self._build_messages(system_prompt, context)

        provider = get_llm_provider()
        max_retries = app_settings.agent_max_retries
        backoff_base = app_settings.agent_retry_backoff_base

        for attempt in range(max_retries + 1):
            t_start = time.monotonic()
            try:
                llm_response = provider.chat(messages)
            except Exception:
                _logger.exception("Agent %s LLM call failed", self.name)
                raise
            latency_ms = int((time.monotonic() - t_start) * 1000)

            if not llm_response.content or not llm_response.content.strip():
                if attempt < max_retries:
                    _logger.warning(
                        "Agent %s received empty response on attempt %d/%d, retrying…",
                        self.name,
                        attempt + 1,
                        max_retries + 1,
                    )
                    time.sleep(backoff_base * (2**attempt))
                    continue
                _logger.warning(
                    "Agent %s received an empty response from LLM provider after %d attempt(s)",
                    self.name,
                    max_retries + 1,
                )
                raise EmptyLLMResponseError(f"Agent '{self.name}' received an empty response from the LLM provider.")
            break

        session_id = f"agent_pipeline:{self.pipeline_id}" if self.pipeline_id else f"agent:{self.name}"
        AIInteraction.objects.create(
            provider=app_settings.ai_provider,
            input_messages=[
                {"role": "system", "content": "[redacted]", "agent": self.name},
                *[m for m in messages if m["role"] != "system"],
            ],
            output=llm_response.content,
            tokens_input=llm_response.tokens_input,
            tokens_output=llm_response.tokens_output,
            cost_usd=llm_response.cost_usd,
            latency_ms=latency_ms,
            user=self.user,
            session_id=session_id,
        )

        return llm_response.content

    @abstractmethod
    def _build_messages(self, system_prompt: str, context: dict[str, Any]) -> list[dict[str, str]]:
        """Собрать список сообщений для LLM на основе контекста."""
        ...
