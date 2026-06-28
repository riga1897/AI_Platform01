"""Адаптер для OpenAI (GPT-4o, GPT-4o-mini и др.)."""

from __future__ import annotations

from openai import OpenAI

from ai_assistant.providers.base import LLMResponse


class OpenAIProvider:
    """Адаптер для OpenAI Chat Completions API."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        self.model = model
        self._client = OpenAI(api_key=api_key)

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
