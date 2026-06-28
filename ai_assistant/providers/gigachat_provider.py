"""Адаптер для GigaChat (Sber AI) с OAuth2 token exchange."""

from __future__ import annotations

import json
import ssl
import urllib.parse
import urllib.request
import uuid

from ai_assistant.providers.base import LLMResponse
from ai_assistant.providers.retry import _call_with_retry

_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
_CHAT_URL = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"
_DEFAULT_MODEL = "GigaChat"


def _make_ssl_context(verify: bool) -> ssl.SSLContext:
    """
    Создать SSL-контекст.

    По умолчанию (verify=True) использует системные CA-сертификаты.
    При verify=False — отключает проверку: используйте ТОЛЬКО в dev/тестах или
    когда в системе отсутствуют российские CA (Минцифры/Rostelecom).
    НИКОГДА не применять в production без явного обоснования.
    """
    if verify:
        return ssl.create_default_context()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class GigaChatProvider:
    """
    Адаптер для GigaChat.

    Шаг 1: Получение OAuth2-токена через POST /api/v2/oauth.
    Шаг 2: Вызов chat completions с Bearer-токеном.
    Документация: https://developers.sber.ru/portal/products/gigachat

    Примечание по TLS: по умолчанию verify_ssl=True (безопасный default).
    GigaChat использует сертификаты российских CA (Минцифры/Rostelecom).
    Если они не установлены в системе, передайте verify_ssl=False и установите
    CA-сертификаты (https://www.gosuslugi.ru/crt). В prod всегда verify_ssl=True.

    Оба HTTP-вызова (_get_token и chat completions) оборачиваются в _call_with_retry()
    с конфигурируемым числом попыток и экспоненциальной задержкой.
    """

    def __init__(
        self,
        credentials: str,
        model: str = _DEFAULT_MODEL,
        verify_ssl: bool = True,
        retry_attempts: int = 3,
        retry_backoff_base: float = 1.0,
    ) -> None:
        self.credentials = credentials
        self.model = model
        self._verify_ssl = verify_ssl
        self._retry_attempts = retry_attempts
        self._retry_backoff_base = retry_backoff_base

    def _get_token_attempt(self) -> str:
        payload = urllib.parse.urlencode({"scope": "GIGACHAT_API_PERS"}).encode()
        req = urllib.request.Request(
            _OAUTH_URL,
            data=payload,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Authorization": f"Basic {self.credentials}",
                "RqUID": str(uuid.uuid4()),
            },
            method="POST",
        )
        ctx = _make_ssl_context(self._verify_ssl)
        with urllib.request.urlopen(req, context=ctx) as resp:
            data = json.loads(resp.read().decode())
        return str(data["access_token"])

    def _get_token(self) -> str:
        return _call_with_retry(
            self._get_token_attempt,
            attempts=self._retry_attempts,
            backoff_base=self._retry_backoff_base,
            label="GigaChat-OAuth",
        )

    def _chat_attempt(self, messages: list[dict], tools: list | None, token: str) -> LLMResponse:
        body: dict = {"model": self.model, "messages": messages}
        if tools:
            body["functions"] = tools

        payload = json.dumps(body).encode()
        ctx = _make_ssl_context(self._verify_ssl)
        req = urllib.request.Request(
            _CHAT_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, context=ctx) as resp:
            data = json.loads(resp.read().decode())

        choices = data.get("choices", [])
        choice = choices[0] if choices else {}
        content = choice.get("message", {}).get("content", "")
        usage = data.get("usage", {})
        return LLMResponse(
            content=content,
            tokens_input=int(usage.get("prompt_tokens", 0)),
            tokens_output=int(usage.get("completion_tokens", 0)),
        )

    def chat(
        self,
        messages: list[dict],
        tools: list | None = None,
    ) -> LLMResponse:
        token = self._get_token()
        return _call_with_retry(
            lambda: self._chat_attempt(messages, tools, token),
            attempts=self._retry_attempts,
            backoff_base=self._retry_backoff_base,
            label="GigaChat",
        )
