"""
Эмбеддинг-провайдеры.

EmbeddingResponse — dataclass с результатом вызова embed().
EmbeddingProvider  — Protocol для реализации адаптеров.

Реализации:
- OpenAIEmbeddingProvider — OpenAI Embeddings API.
- OpenAICompatibleEmbeddingProvider — OpenAI-совместимые сервера (LM Studio, vLLM).
- YandexEmbeddingProvider — Yandex Foundation Models textEmbedding API.
- GigaChatEmbeddingProvider — GigaChat Embeddings API (OAuth2).
- FakeEmbeddingProvider — детерминированный хэш-эмбеддинг для тестов и dev.

Фабрика get_embedding_provider() читает EMBEDDING_PROVIDER из app_settings.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import ssl
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from typing import Protocol

from ai_assistant.providers.retry import _call_with_retry  # noqa: F401  (re-exported for tests)

log = logging.getLogger(__name__)


@dataclass
class EmbeddingResponse:
    """Ответ embed() — список векторов и статистика токенов."""

    vectors: list[list[float]]
    tokens_input: int = 0
    cost_usd: float = field(default=0.0)


class EmbeddingProvider(Protocol):
    """Интерфейс провайдера эмбеддингов."""

    dim: int

    def embed(self, texts: list[str]) -> EmbeddingResponse:
        """Превратить список строк в список векторов одинаковой размерности."""
        ...


class FakeEmbeddingProvider:
    """
    Детерминированный fake-провайдер для тестов и dev-режима.

    Вектор формируется из SHA-256 строки: каждый байт нормализуется
    в диапазон [-1, 1] и повторяется/обрезается до нужной размерности,
    после чего нормируется до единичной длины (для удобства cosine).
    """

    def __init__(self, dim: int) -> None:
        if dim <= 0:
            raise ValueError("EMBEDDING_DIM должно быть положительным целым.")
        self.dim = dim

    def _vector_for(self, text: str) -> list[float]:
        # Несколько SHA-256 раундов чтобы покрыть произвольную размерность.
        seed = text.encode("utf-8")
        raw = bytearray()
        counter = 0
        while len(raw) < self.dim:
            h = hashlib.sha256(seed + counter.to_bytes(4, "little")).digest()
            raw.extend(h)
            counter += 1
        floats = [(b - 127.5) / 127.5 for b in raw[: self.dim]]
        norm = math.sqrt(sum(x * x for x in floats)) or 1.0
        return [x / norm for x in floats]

    def embed(self, texts: list[str]) -> EmbeddingResponse:
        vectors = [self._vector_for(t) for t in texts]
        # Простая оценка «токенов» — суммарная длина в символах / 4.
        tokens_input = sum(max(1, len(t) // 4) for t in texts)
        return EmbeddingResponse(vectors=vectors, tokens_input=tokens_input)


# Реестр размерностей известных OpenAI и OpenAI-совместимых embedding-моделей.
# Неизвестные модели тихо пропускаются: нет записи в реестре — нет валидации.
_OPENAI_MODEL_DIMS: dict[str, int] = {
    "text-embedding-ada-002": 1536,
    "text-embedding-3-small": 1536,
    "text-embedding-3-large": 3072,
}


class OpenAIEmbeddingProvider:
    """Адаптер OpenAI Embeddings API."""

    def __init__(self, api_key: str, model: str, dim: int) -> None:
        from openai import OpenAI

        self.model = model
        self.dim = dim
        self._client = OpenAI(api_key=api_key)

    @property
    def native_dim(self) -> int | None:
        """Return the known native dimension for this model, or None if unknown."""
        return _OPENAI_MODEL_DIMS.get(self.model)

    def embed(self, texts: list[str]) -> EmbeddingResponse:
        response = self._client.embeddings.create(model=self.model, input=texts)
        vectors = [list(item.embedding) for item in response.data]
        usage = getattr(response, "usage", None)
        tokens_input = getattr(usage, "prompt_tokens", 0) if usage else 0
        return EmbeddingResponse(vectors=vectors, tokens_input=tokens_input)


class OpenAICompatibleEmbeddingProvider:
    """Адаптер для OpenAI-совместимых серверов (LM Studio, Ollama, vLLM, …)."""

    def __init__(
        self,
        base_url: str,
        model: str,
        dim: int,
        api_key: str = "lm-studio",
    ) -> None:
        from openai import OpenAI

        self.model = model
        self.dim = dim
        self._client = OpenAI(api_key=api_key, base_url=base_url)

    @property
    def native_dim(self) -> int | None:
        """Return the known native dimension for this model, or None if unknown."""
        return _OPENAI_MODEL_DIMS.get(self.model)

    def embed(self, texts: list[str]) -> EmbeddingResponse:
        response = self._client.embeddings.create(model=self.model, input=texts)
        vectors = [list(item.embedding) for item in response.data]
        usage = getattr(response, "usage", None)
        tokens_input = getattr(usage, "prompt_tokens", 0) if usage else 0
        if vectors:
            actual_dim = len(vectors[0])
            if actual_dim != self.dim:
                log.warning(
                    "OpenAICompatibleEmbeddingProvider: model '%s' returned %d-dim vectors "
                    "but EMBEDDING_DIM=%d. Update EMBEDDING_DIM=%d and re-run migrations "
                    "before indexing to avoid storing wrong-shaped vectors.",
                    self.model,
                    actual_dim,
                    self.dim,
                    actual_dim,
                )
        return EmbeddingResponse(vectors=vectors, tokens_input=tokens_input)


_YANDEX_EMBED_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding"
_YANDEX_EMBED_MODEL = "text-search-doc"


class YandexEmbeddingProvider:
    """
    Адаптер Yandex Foundation Models textEmbedding API.

    Документация: https://yandex.cloud/ru/docs/foundation-models/embeddings/

    Yandex API принимает ОДИН текст за вызов, поэтому embed() выполняет N
    последовательных запросов. Размерность вектора — 256 (text-search-doc/query).
    Переопределите EMBEDDING_DIM=256 если используете этот провайдер.

    Аутентификация: Api-Key через заголовок Authorization.

    Каждый HTTP-вызов оборачивается в _call_with_retry() с конфигурируемым
    числом попыток и экспоненциальной задержкой (EMBEDDING_RETRY_ATTEMPTS /
    EMBEDDING_RETRY_BACKOFF_BASE).
    """

    native_dim: int = 256

    def __init__(
        self,
        api_key: str,
        folder_id: str,
        model: str = _YANDEX_EMBED_MODEL,
        dim: int = 256,
        retry_attempts: int = 3,
        retry_backoff_base: float = 1.0,
    ) -> None:
        self.api_key = api_key
        self.folder_id = folder_id
        self.model = model
        self.dim = dim
        self._retry_attempts = retry_attempts
        self._retry_backoff_base = retry_backoff_base

    def _model_uri(self) -> str:
        return f"emb://{self.folder_id}/{self.model}/latest"

    def _embed_one_attempt(self, text: str) -> tuple[list[float], int]:
        payload = json.dumps({"modelUri": self._model_uri(), "text": text}).encode()
        req = urllib.request.Request(
            _YANDEX_EMBED_URL,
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
        embedding: list[float] = data["embedding"]
        num_tokens: int = int(data.get("numTokens", 0))
        return embedding, num_tokens

    def _embed_one(self, text: str) -> tuple[list[float], int]:
        return _call_with_retry(
            lambda: self._embed_one_attempt(text),
            attempts=self._retry_attempts,
            backoff_base=self._retry_backoff_base,
        )

    def embed(self, texts: list[str]) -> EmbeddingResponse:
        vectors: list[list[float]] = []
        total_tokens = 0
        for text in texts:
            vec, tokens = self._embed_one(text)
            vectors.append(vec)
            total_tokens += tokens
        return EmbeddingResponse(vectors=vectors, tokens_input=total_tokens)


_GIGACHAT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
_GIGACHAT_EMBED_URL = "https://gigachat.devices.sberbank.ru/api/v1/embeddings"
_GIGACHAT_EMBED_MODEL = "Embeddings"


def _gigachat_ssl_context(verify: bool) -> ssl.SSLContext:
    if verify:
        return ssl.create_default_context()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class GigaChatEmbeddingProvider:
    """
    Адаптер GigaChat Embeddings API.

    Документация: https://developers.sber.ru/docs/ru/gigachat/api/reference/rest/post-embeddings

    Шаг 1: Получение OAuth2 Bearer-токена (GIGACHAT_CREDENTIALS — base64-encoded
            «client_id:client_secret» из developer.sber.ru).
    Шаг 2: POST /api/v1/embeddings с Bearer-токеном.

    GigaChat принимает список текстов в одном запросе (batch).
    Размерность вектора зависит от модели; по умолчанию 1024 («Embeddings»).
    Переопределите EMBEDDING_DIM=1024 если используете этот провайдер.

    Примечание по TLS: GigaChat использует российские CA (Минцифры/Rostelecom).
    В dev/тестах передайте verify_ssl=False. В prod всегда verify_ssl=True.

    Оба HTTP-вызова (_get_token и embeddings) оборачиваются в _call_with_retry()
    с конфигурируемым числом попыток и экспоненциальной задержкой.
    """

    native_dim: int = 1024

    def __init__(
        self,
        credentials: str,
        model: str = _GIGACHAT_EMBED_MODEL,
        dim: int = 1024,
        verify_ssl: bool = True,
        retry_attempts: int = 3,
        retry_backoff_base: float = 1.0,
    ) -> None:
        self.credentials = credentials
        self.model = model
        self.dim = dim
        self._verify_ssl = verify_ssl
        self._retry_attempts = retry_attempts
        self._retry_backoff_base = retry_backoff_base

    def _get_token_attempt(self) -> str:
        payload = urllib.parse.urlencode({"scope": "GIGACHAT_API_PERS"}).encode()
        req = urllib.request.Request(
            _GIGACHAT_OAUTH_URL,
            data=payload,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Authorization": f"Basic {self.credentials}",
                "RqUID": str(uuid.uuid4()),
            },
            method="POST",
        )
        ctx = _gigachat_ssl_context(self._verify_ssl)
        with urllib.request.urlopen(req, context=ctx) as resp:
            data = json.loads(resp.read().decode())
        return str(data["access_token"])

    def _get_token(self) -> str:
        return _call_with_retry(
            self._get_token_attempt,
            attempts=self._retry_attempts,
            backoff_base=self._retry_backoff_base,
        )

    def _embed_attempt(self, texts: list[str], token: str) -> tuple[list[list[float]], int]:
        payload = json.dumps({"model": self.model, "input": texts}).encode()
        ctx = _gigachat_ssl_context(self._verify_ssl)
        req = urllib.request.Request(
            _GIGACHAT_EMBED_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, context=ctx) as resp:
            data = json.loads(resp.read().decode())
        items = sorted(data.get("data", []), key=lambda x: x["index"])
        vectors = [item["embedding"] for item in items]
        usage = data.get("usage", {})
        tokens_input = int(usage.get("prompt_tokens", 0))
        return vectors, tokens_input

    def embed(self, texts: list[str]) -> EmbeddingResponse:
        token = self._get_token()
        vectors, tokens_input = _call_with_retry(
            lambda: self._embed_attempt(texts, token),
            attempts=self._retry_attempts,
            backoff_base=self._retry_backoff_base,
        )
        return EmbeddingResponse(vectors=vectors, tokens_input=tokens_input)


def _warn_if_dim_mismatch(provider: object, configured_dim: int, *, is_prod: bool = False) -> None:
    """
    Check EMBEDDING_DIM against the provider's native_dim.

    - In dev/preprod: emit a WARNING so local experimentation isn't blocked.
    - In prod: raise ImproperlyConfigured to prevent silent vector-storage corruption.
    """
    native = getattr(provider, "native_dim", None)
    if native is not None and native != configured_dim:
        provider_name = type(provider).__name__
        msg = (
            f"{provider_name} returns {native}-dim vectors but EMBEDDING_DIM={configured_dim}. "
            f"Set EMBEDDING_DIM={native} and re-run migrations before indexing."
        )
        if is_prod:
            from django.core.exceptions import ImproperlyConfigured

            raise ImproperlyConfigured(msg)
        log.warning(msg)


def get_embedding_provider() -> EmbeddingProvider:
    """
    Создать и вернуть провайдер эмбеддингов на основе EMBEDDING_PROVIDER.

    Поддерживаемые значения: openai, openai_compatible, yandexgpt, gigachat, fake.
    При неизвестном значении — ValueError.
    """
    from electronics_network.config import app_settings

    provider = app_settings.embedding_provider
    model = app_settings.embedding_model
    dim = app_settings.embedding_dim
    retry_attempts = app_settings.embedding_retry_attempts
    retry_backoff_base = app_settings.embedding_retry_backoff_base

    # ``auto`` — наследуем выбор у AI_PROVIDER.
    if provider == "auto":
        provider = app_settings.ai_provider

    if provider == "fake":
        return FakeEmbeddingProvider(dim=dim)

    is_prod = app_settings.environment == "prod"

    if provider == "openai":
        openai_inst = OpenAIEmbeddingProvider(
            api_key=app_settings.openai_api_key,
            model=model,
            dim=dim,
        )
        _warn_if_dim_mismatch(openai_inst, dim, is_prod=is_prod)
        return openai_inst

    if provider == "openai_compatible":
        compat_inst = OpenAICompatibleEmbeddingProvider(
            base_url=app_settings.local_llm_base_url,
            model=model,
            dim=dim,
        )
        _warn_if_dim_mismatch(compat_inst, dim, is_prod=is_prod)
        return compat_inst

    if provider == "yandexgpt":
        yandex_inst = YandexEmbeddingProvider(
            api_key=app_settings.yandex_api_key,
            folder_id=app_settings.yandex_folder_id,
            dim=dim,
            retry_attempts=retry_attempts,
            retry_backoff_base=retry_backoff_base,
        )
        _warn_if_dim_mismatch(yandex_inst, dim, is_prod=is_prod)
        return yandex_inst

    if provider == "gigachat":
        gigachat_inst = GigaChatEmbeddingProvider(
            credentials=app_settings.gigachat_credentials,
            dim=dim,
            retry_attempts=retry_attempts,
            retry_backoff_base=retry_backoff_base,
        )
        _warn_if_dim_mismatch(gigachat_inst, dim, is_prod=is_prod)
        return gigachat_inst

    raise ValueError(f"Неизвестный EMBEDDING_PROVIDER: '{provider}'")
