"""Адаптер для OpenAI-совместимых серверов (LM Studio, Ollama, vLLM и др.)."""

from __future__ import annotations

from openai import OpenAI

from ai_assistant.providers.base import LLMResponse


class OpenAICompatibleProvider:
    """Адаптер для OpenAI-совместимого сервера с произвольным base_url."""

    def __init__(
        self,
        base_url: str,
        api_key: str = "lm-studio",
        model: str = "local-model",
    ) -> None:
        self.model = model
        self._client = OpenAI(api_key=api_key, base_url=base_url)

    def chat(
        self,
        messages: list[dict],
        tools: list | None = None,
    ) -> LLMResponse:
        kwargs: dict = {"model": self.model, "messages": messages}
        if tools:
            kwargs["tools"] = tools

        response = self._client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        usage = response.usage
        return LLMResponse(
            content=choice.message.content or "",
            tokens_input=usage.prompt_tokens if usage else 0,
            tokens_output=usage.completion_tokens if usage else 0,
        )
