"""Адаптер для YandexGPT (Yandex Foundation Models API)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from ai_assistant.providers.base import LLMResponse
from ai_assistant.providers.retry import _call_with_retry

_YANDEX_API_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
_DEFAULT_MODEL = "yandexgpt-lite"


class YandexGPTProvider:
    """
    Адаптер для YandexGPT.

    Использует собственный REST API Yandex Foundation Models.
    Документация: https://yandex.cloud/ru/docs/foundation-models/

    HTTP-вызов оборачивается в _call_with_retry() с конфигурируемым
    числом попыток и экспоненциальной задержкой (LLM_RETRY_ATTEMPTS /
    LLM_RETRY_BACKOFF_BASE).
    """

    def __init__(
        self,
        api_key: str,
        folder_id: str,
        model: str = _DEFAULT_MODEL,
        retry_attempts: int = 3,
        retry_backoff_base: float = 1.0,
    ) -> None:
        self.api_key = api_key
        self.folder_id = folder_id
        self.model = model
        self._retry_attempts = retry_attempts
        self._retry_backoff_base = retry_backoff_base

    def _model_uri(self) -> str:
        return f"gpt://{self.folder_id}/{self.model}/latest"

    def _chat_attempt(self, messages: list[dict]) -> LLMResponse:
        yandex_messages = [
            {"role": msg["role"], "text": msg.get("content", "")}
            for msg in messages
        ]
        payload = json.dumps(
            {
                "modelUri": self._model_uri(),
                "completionOptions": {"stream": False, "temperature": 0.6},
                "messages": yandex_messages,
            }
        ).encode()

        req = urllib.request.Request(
            _YANDEX_API_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Api-Key {self.api_key}",
                "x-folder-id": self.folder_id,
            },
            method="POST",
        )

        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode())

        result = data.get("result", {})
        alternatives = result.get("alternatives", [])
        content = alternatives[0].get("message", {}).get("text", "") if alternatives else ""
        usage = result.get("usage", {})
        return LLMResponse(
            content=content,
            tokens_input=int(usage.get("inputTextTokens", 0)),
            tokens_output=int(usage.get("completionTokens", 0)),
        )

    def chat(
        self,
        messages: list[dict],
        tools: list | None = None,
    ) -> LLMResponse:
        return _call_with_retry(
            lambda: self._chat_attempt(messages),
            attempts=self._retry_attempts,
            backoff_base=self._retry_backoff_base,
            label="YandexGPT",
        )
