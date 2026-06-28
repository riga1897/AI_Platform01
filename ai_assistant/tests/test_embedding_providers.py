"""
Тесты для YandexEmbeddingProvider, GigaChatEmbeddingProvider
и авто-резолюции get_embedding_provider() для всех четырёх AI-провайдеров.

Включает тесты retry-логики: transient failures → success.

Все HTTP-запросы замокированы — реальные сетевые вызовы не выполняются.
"""

from __future__ import annotations

import json
import urllib.error
from http.client import HTTPMessage
from unittest.mock import MagicMock, patch

import pytest

from ai_assistant.providers.embeddings import (
    _OPENAI_MODEL_DIMS,
    EmbeddingResponse,
    FakeEmbeddingProvider,
    GigaChatEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    OpenAIEmbeddingProvider,
    YandexEmbeddingProvider,
    _call_with_retry,
    _warn_if_dim_mismatch,
    get_embedding_provider,
)
from ai_assistant.providers.retry import RetryExhaustedError

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_urlopen_mock(response_body: dict):
    """Возвращает контекстный менеджер-мок для urllib.request.urlopen."""
    cm = MagicMock()
    cm.__enter__ = MagicMock(return_value=cm)
    cm.__exit__ = MagicMock(return_value=False)
    cm.read.return_value = json.dumps(response_body).encode()
    return cm


def _make_http_error(status: int, retry_after: str | None = None) -> urllib.error.HTTPError:
    """Создать HTTPError с заданным статусом и опциональным Retry-After заголовком."""
    headers = HTTPMessage()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError(
        url="https://example.com",
        code=status,
        msg=f"HTTP {status}",
        hdrs=headers,
        fp=None,
    )


_YANDEX_EMBED_RESPONSE = {"embedding": [0.1] * 256, "numTokens": 10}

_GIGACHAT_OAUTH_RESPONSE = {
    "access_token": "test-bearer-token",
    "expires_at": 9999999999,
}


def _gigachat_embed_response(vectors: list[list[float]]) -> dict:
    return {
        "data": [{"index": i, "embedding": v, "object": "embedding"} for i, v in enumerate(vectors)],
        "usage": {
            "prompt_tokens": len(vectors) * 3,
            "total_tokens": len(vectors) * 3,
        },
    }


# ---------------------------------------------------------------------------
# _call_with_retry unit tests
# ---------------------------------------------------------------------------


class TestCallWithRetry:
    """Тесты вспомогательной функции _call_with_retry."""

    def test_success_on_first_attempt(self):
        fn = MagicMock(return_value="ok")
        result = _call_with_retry(fn, attempts=3, backoff_base=0.0)
        assert result == "ok"
        fn.assert_called_once()

    def test_retries_on_http_503(self):
        fn = MagicMock(side_effect=[_make_http_error(503), "ok"])
        with patch("ai_assistant.providers.retry.time.sleep"):
            result = _call_with_retry(fn, attempts=3, backoff_base=0.0)
        assert result == "ok"
        assert fn.call_count == 2

    def test_retries_on_http_500(self):
        fn = MagicMock(side_effect=[_make_http_error(500), _make_http_error(500), "ok"])
        with patch("ai_assistant.providers.retry.time.sleep"):
            result = _call_with_retry(fn, attempts=3, backoff_base=0.0)
        assert result == "ok"
        assert fn.call_count == 3

    def test_raises_immediately_on_non_retryable_404(self):
        fn = MagicMock(side_effect=_make_http_error(404))
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            _call_with_retry(fn, attempts=3, backoff_base=0.0)
        assert exc_info.value.code == 404
        fn.assert_called_once()

    def test_raises_after_all_attempts_exhausted(self):
        fn = MagicMock(side_effect=_make_http_error(503))
        with (
            patch("ai_assistant.providers.retry.time.sleep"),
            pytest.raises(RetryExhaustedError) as exc_info,
        ):
            _call_with_retry(fn, attempts=3, backoff_base=0.0)
        assert fn.call_count == 3
        assert isinstance(exc_info.value.last_error, urllib.error.HTTPError)
        assert exc_info.value.last_error.code == 503

    def test_http_429_respects_retry_after_header(self):
        err = _make_http_error(429, retry_after="7")
        fn = MagicMock(side_effect=[err, "ok"])
        sleep_calls: list[float] = []

        def fake_sleep(secs: float) -> None:
            sleep_calls.append(secs)

        with patch("ai_assistant.providers.retry.time.sleep", side_effect=fake_sleep):
            result = _call_with_retry(fn, attempts=3, backoff_base=1.0)

        assert result == "ok"
        assert sleep_calls == [7.0]

    def test_http_429_fallback_to_backoff_without_retry_after(self):
        err = _make_http_error(429)
        fn = MagicMock(side_effect=[err, "ok"])
        sleep_calls: list[float] = []

        def fake_sleep(secs: float) -> None:
            sleep_calls.append(secs)

        with patch("ai_assistant.providers.retry.time.sleep", side_effect=fake_sleep):
            result = _call_with_retry(fn, attempts=3, backoff_base=2.0)

        assert result == "ok"
        assert sleep_calls == [2.0]

    def test_exponential_backoff_delays(self):
        err_503 = _make_http_error(503)
        fn = MagicMock(side_effect=[err_503, err_503, "ok"])
        sleep_calls: list[float] = []

        def fake_sleep(secs: float) -> None:
            sleep_calls.append(secs)

        with patch("ai_assistant.providers.retry.time.sleep", side_effect=fake_sleep):
            _call_with_retry(fn, attempts=3, backoff_base=1.0)

        assert sleep_calls[0] == 1.0
        assert sleep_calls[1] == 2.0

    def test_retries_on_os_error(self):
        fn = MagicMock(side_effect=[OSError("connection reset"), "ok"])
        with patch("ai_assistant.providers.retry.time.sleep"):
            result = _call_with_retry(fn, attempts=3, backoff_base=0.0)
        assert result == "ok"
        assert fn.call_count == 2

    def test_os_error_raises_after_all_attempts(self):
        fn = MagicMock(side_effect=OSError("timeout"))
        with (
            patch("ai_assistant.providers.retry.time.sleep"),
            pytest.raises(RetryExhaustedError) as exc_info,
        ):
            _call_with_retry(fn, attempts=2, backoff_base=0.0)
        assert fn.call_count == 2
        assert isinstance(exc_info.value.last_error, OSError)

    def test_single_attempt_raises_immediately(self):
        fn = MagicMock(side_effect=_make_http_error(503))
        with pytest.raises(RetryExhaustedError) as exc_info:
            _call_with_retry(fn, attempts=1, backoff_base=1.0)
        fn.assert_called_once()
        assert exc_info.value.last_error.code == 503


# ---------------------------------------------------------------------------
# YandexEmbeddingProvider
# ---------------------------------------------------------------------------


class TestYandexEmbeddingProvider:
    def _make_provider(self, retry_attempts: int = 1, retry_backoff_base: float = 0.0) -> YandexEmbeddingProvider:
        return YandexEmbeddingProvider(
            api_key="test-yandex-key",
            folder_id="test-folder",
            dim=256,
            retry_attempts=retry_attempts,
            retry_backoff_base=retry_backoff_base,
        )

    def test_model_uri(self):
        p = self._make_provider()
        assert p._model_uri() == "emb://test-folder/text-search-doc/latest"

    def test_embed_single_text(self):
        p = self._make_provider()
        with patch(
            "ai_assistant.providers.embeddings.urllib.request.urlopen",
            return_value=_make_urlopen_mock(_YANDEX_EMBED_RESPONSE),
        ):
            result = p.embed(["Hello world"])

        assert isinstance(result, EmbeddingResponse)
        assert len(result.vectors) == 1
        assert result.vectors[0] == _YANDEX_EMBED_RESPONSE["embedding"]
        assert result.tokens_input == 10

    def test_embed_multiple_texts_calls_api_per_text(self):
        p = self._make_provider()
        with patch(
            "ai_assistant.providers.embeddings.urllib.request.urlopen",
            return_value=_make_urlopen_mock(_YANDEX_EMBED_RESPONSE),
        ) as mock_urlopen:
            result = p.embed(["text1", "text2", "text3"])

        assert mock_urlopen.call_count == 3
        assert len(result.vectors) == 3
        assert result.tokens_input == 30

    def test_embed_request_contains_correct_headers(self):
        p = self._make_provider()
        captured_req: list = []

        def fake_urlopen(req, **kwargs):
            captured_req.append(req)
            return _make_urlopen_mock(_YANDEX_EMBED_RESPONSE)

        with patch(
            "ai_assistant.providers.embeddings.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            p.embed(["test"])

        assert len(captured_req) == 1
        req = captured_req[0]
        assert "Api-Key test-yandex-key" in req.get_header("Authorization")
        assert req.get_header("X-folder-id") == "test-folder"

    def test_embed_tokens_missing_defaults_to_zero(self):
        response_without_tokens = {"embedding": [0.1] * 256}
        p = self._make_provider()
        with patch(
            "ai_assistant.providers.embeddings.urllib.request.urlopen",
            return_value=_make_urlopen_mock(response_without_tokens),
        ):
            result = p.embed(["text"])

        assert result.tokens_input == 0

    def test_custom_model_uri(self):
        p = YandexEmbeddingProvider(
            api_key="k",
            folder_id="f",
            model="text-search-query",
            dim=256,
        )
        assert "text-search-query" in p._model_uri()

    def test_dim_attribute(self):
        p = self._make_provider()
        assert p.dim == 256

    def test_embed_accumulates_tokens_across_texts(self):
        responses = iter(
            [
                {"embedding": [0.1] * 256, "numTokens": 4},
                {"embedding": [0.2] * 256, "numTokens": 7},
            ]
        )

        def fake_urlopen(req, **kwargs):
            return _make_urlopen_mock(next(responses))

        p = self._make_provider()
        with patch(
            "ai_assistant.providers.embeddings.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            result = p.embed(["first", "second"])

        assert result.tokens_input == 11
        assert len(result.vectors) == 2

    def test_transient_503_then_success(self):
        """Первый вызов — 503, второй — успех. Должны получить правильный вектор."""
        p = self._make_provider(retry_attempts=3, retry_backoff_base=0.0)
        call_count = 0

        def fake_urlopen(req, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise _make_http_error(503)
            return _make_urlopen_mock(_YANDEX_EMBED_RESPONSE)

        with (
            patch("ai_assistant.providers.embeddings.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            result = p.embed(["hello"])

        assert call_count == 2
        assert result.vectors[0] == _YANDEX_EMBED_RESPONSE["embedding"]
        assert result.tokens_input == 10

    def test_429_waits_retry_after_then_succeeds(self):
        """HTTP 429 с Retry-After → пауза из заголовка → успех."""
        p = self._make_provider(retry_attempts=3, retry_backoff_base=1.0)
        call_count = 0
        sleep_durations: list[float] = []

        def fake_urlopen(req, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise _make_http_error(429, retry_after="5")
            return _make_urlopen_mock(_YANDEX_EMBED_RESPONSE)

        def fake_sleep(secs: float) -> None:
            sleep_durations.append(secs)

        with (
            patch("ai_assistant.providers.embeddings.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep", side_effect=fake_sleep),
        ):
            result = p.embed(["text"])

        assert sleep_durations == [5.0]
        assert result.vectors[0] == _YANDEX_EMBED_RESPONSE["embedding"]

    def test_all_attempts_fail_raises(self):
        """Если все попытки провалились — исключение поднимается наверх."""
        p = self._make_provider(retry_attempts=2, retry_backoff_base=0.0)

        with (
            patch(
                "ai_assistant.providers.embeddings.urllib.request.urlopen",
                side_effect=_make_http_error(503),
            ),
            patch("ai_assistant.providers.retry.time.sleep"),
            pytest.raises(RetryExhaustedError) as exc_info,
        ):
            p.embed(["text"])
        assert isinstance(exc_info.value.last_error, urllib.error.HTTPError)
        assert exc_info.value.last_error.code == 503


# ---------------------------------------------------------------------------
# GigaChatEmbeddingProvider
# ---------------------------------------------------------------------------


class TestGigaChatEmbeddingProvider:
    def _make_provider(self, retry_attempts: int = 1, retry_backoff_base: float = 0.0) -> GigaChatEmbeddingProvider:
        return GigaChatEmbeddingProvider(
            credentials="dGVzdA==",
            dim=1024,
            verify_ssl=False,
            retry_attempts=retry_attempts,
            retry_backoff_base=retry_backoff_base,
        )

    def _setup_urlopen(self, embed_vectors: list[list[float]]):
        """Возвращает side_effect-функцию: 1-й вызов OAuth, 2-й — embed."""
        call_count = 0
        oauth_cm = _make_urlopen_mock(_GIGACHAT_OAUTH_RESPONSE)
        embed_cm = _make_urlopen_mock(_gigachat_embed_response(embed_vectors))

        def fake_urlopen(req, context=None):
            nonlocal call_count
            call_count += 1
            return oauth_cm if call_count == 1 else embed_cm

        return fake_urlopen

    def test_embed_single_text(self):
        vector = [0.2] * 1024
        p = self._make_provider()

        with patch(
            "ai_assistant.providers.embeddings.urllib.request.urlopen",
            side_effect=self._setup_urlopen([vector]),
        ):
            result = p.embed(["Hello GigaChat"])

        assert isinstance(result, EmbeddingResponse)
        assert len(result.vectors) == 1
        assert result.vectors[0] == vector
        assert result.tokens_input == 3

    def test_embed_multiple_texts(self):
        vectors = [[float(i) * 0.1] * 1024 for i in range(3)]
        p = self._make_provider()

        with patch(
            "ai_assistant.providers.embeddings.urllib.request.urlopen",
            side_effect=self._setup_urlopen(vectors),
        ):
            result = p.embed(["a", "b", "c"])

        assert len(result.vectors) == 3
        assert result.tokens_input == 9

    def test_embed_request_uses_bearer_token(self):
        vector = [0.0] * 1024
        p = self._make_provider()
        captured_reqs: list = []

        call_count = 0
        oauth_cm = _make_urlopen_mock(_GIGACHAT_OAUTH_RESPONSE)
        embed_cm = _make_urlopen_mock(_gigachat_embed_response([vector]))

        def fake_urlopen(req, context=None):
            nonlocal call_count
            captured_reqs.append(req)
            call_count += 1
            return oauth_cm if call_count == 1 else embed_cm

        with patch(
            "ai_assistant.providers.embeddings.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            p.embed(["test"])

        assert len(captured_reqs) == 2
        embed_req = captured_reqs[1]
        assert "Bearer test-bearer-token" in embed_req.get_header("Authorization")

    def test_embed_items_sorted_by_index(self):
        vectors = [[float(i)] * 1024 for i in range(3)]
        shuffled_response = {
            "data": [
                {"index": 2, "embedding": vectors[2], "object": "embedding"},
                {"index": 0, "embedding": vectors[0], "object": "embedding"},
                {"index": 1, "embedding": vectors[1], "object": "embedding"},
            ],
            "usage": {"prompt_tokens": 0},
        }
        p = self._make_provider()

        call_count = 0
        oauth_cm = _make_urlopen_mock(_GIGACHAT_OAUTH_RESPONSE)
        embed_cm = _make_urlopen_mock(shuffled_response)

        def fake_urlopen(req, context=None):
            nonlocal call_count
            call_count += 1
            return oauth_cm if call_count == 1 else embed_cm

        with patch(
            "ai_assistant.providers.embeddings.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            result = p.embed(["x", "y", "z"])

        assert result.vectors[0] == vectors[0]
        assert result.vectors[1] == vectors[1]
        assert result.vectors[2] == vectors[2]

    def test_dim_attribute(self):
        p = self._make_provider()
        assert p.dim == 1024

    def test_oauth_credentials_sent_in_basic_auth_header(self):
        vector = [0.0] * 1024
        p = self._make_provider()
        captured_reqs: list = []

        call_count = 0
        oauth_cm = _make_urlopen_mock(_GIGACHAT_OAUTH_RESPONSE)
        embed_cm = _make_urlopen_mock(_gigachat_embed_response([vector]))

        def fake_urlopen(req, context=None):
            nonlocal call_count
            captured_reqs.append(req)
            call_count += 1
            return oauth_cm if call_count == 1 else embed_cm

        with patch(
            "ai_assistant.providers.embeddings.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            p.embed(["test"])

        oauth_req = captured_reqs[0]
        assert "Basic dGVzdA==" in oauth_req.get_header("Authorization")

    def test_verify_ssl_false_uses_insecure_context(self):
        import ssl

        from ai_assistant.providers.embeddings import _gigachat_ssl_context

        ctx = _gigachat_ssl_context(False)
        assert ctx.verify_mode == ssl.CERT_NONE
        assert ctx.check_hostname is False

    def test_verify_ssl_true_calls_create_default_context(self):
        with patch("ai_assistant.providers.embeddings.ssl.create_default_context") as mock_ctx:
            mock_ctx.return_value = MagicMock()
            from ai_assistant.providers.embeddings import _gigachat_ssl_context

            result = _gigachat_ssl_context(True)

        mock_ctx.assert_called_once()
        assert result is mock_ctx.return_value

    def test_token_fetch_retries_on_503_then_succeeds(self):
        """OAuth token fetch: 503 → retry → токен получен → embed проходит."""
        p = self._make_provider(retry_attempts=3, retry_backoff_base=0.0)
        vector = [0.5] * 1024
        call_count = 0
        oauth_cm = _make_urlopen_mock(_GIGACHAT_OAUTH_RESPONSE)
        embed_cm = _make_urlopen_mock(_gigachat_embed_response([vector]))

        def fake_urlopen(req, context=None):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise _make_http_error(503)
            if call_count == 2:
                return oauth_cm
            return embed_cm

        with (
            patch("ai_assistant.providers.embeddings.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            result = p.embed(["test"])

        assert result.vectors[0] == vector
        assert call_count == 3

    def test_embed_call_retries_on_503_then_succeeds(self):
        """Embed HTTP call: OAuth OK → embed 503 → retry → success."""
        p = self._make_provider(retry_attempts=3, retry_backoff_base=0.0)
        vector = [0.7] * 1024
        call_count = 0
        oauth_cm = _make_urlopen_mock(_GIGACHAT_OAUTH_RESPONSE)
        embed_cm = _make_urlopen_mock(_gigachat_embed_response([vector]))

        def fake_urlopen(req, context=None):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return oauth_cm
            if call_count == 2:
                raise _make_http_error(503)
            return embed_cm

        with (
            patch("ai_assistant.providers.embeddings.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            result = p.embed(["hello"])

        assert result.vectors[0] == vector
        assert call_count == 3

    def test_429_retry_after_respected_on_embed(self):
        """HTTP 429 с Retry-After на embed-запросе → пауза из заголовка."""
        p = self._make_provider(retry_attempts=3, retry_backoff_base=1.0)
        vector = [0.3] * 1024
        call_count = 0
        sleep_durations: list[float] = []
        oauth_cm = _make_urlopen_mock(_GIGACHAT_OAUTH_RESPONSE)
        embed_cm = _make_urlopen_mock(_gigachat_embed_response([vector]))

        def fake_urlopen(req, context=None):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return oauth_cm
            if call_count == 2:
                raise _make_http_error(429, retry_after="3")
            return embed_cm

        def fake_sleep(secs: float) -> None:
            sleep_durations.append(secs)

        with (
            patch("ai_assistant.providers.embeddings.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep", side_effect=fake_sleep),
        ):
            result = p.embed(["text"])

        assert sleep_durations == [3.0]
        assert result.vectors[0] == vector


# ---------------------------------------------------------------------------
# OpenAICompatibleEmbeddingProvider — dimension mismatch check
# ---------------------------------------------------------------------------


class TestOpenAICompatibleEmbeddingProviderDimCheck:
    """
    Проверяет, что OpenAICompatibleEmbeddingProvider логирует WARNING,
    когда реальная размерность вектора не совпадает с EMBEDDING_DIM.
    """

    def _make_openai_response(self, vectors: list[list[float]]):
        """Создаёт мок-ответ openai.Embeddings.create()."""
        response = MagicMock()
        response.data = [MagicMock(embedding=v) for v in vectors]
        response.usage = MagicMock(prompt_tokens=len(vectors) * 5)
        return response

    def _make_provider(self, dim: int = 1536) -> OpenAICompatibleEmbeddingProvider:
        with patch("openai.OpenAI"):
            provider = OpenAICompatibleEmbeddingProvider(
                base_url="http://localhost:1234/v1",
                model="nomic-embed-text",
                dim=dim,
            )
        return provider

    def test_no_warning_when_dim_matches(self, caplog):
        """Нет предупреждения, когда размерность совпадает с EMBEDDING_DIM."""
        provider = self._make_provider(dim=768)
        provider._client.embeddings.create.return_value = self._make_openai_response([[0.1] * 768])
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            result = provider.embed(["hello"])
        assert len(result.vectors) == 1
        assert len(result.vectors[0]) == 768
        assert not any("EMBEDDING_DIM" in r.getMessage() for r in caplog.records)

    def test_warning_when_actual_dim_differs_from_configured(self, caplog):
        """WARNING логируется, когда модель возвращает векторы неожиданной размерности."""
        provider = self._make_provider(dim=1536)
        provider._client.embeddings.create.return_value = self._make_openai_response([[0.1] * 768])
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            result = provider.embed(["hello"])
        assert len(result.vectors) == 1
        warning_messages = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
        assert any("768" in msg and "EMBEDDING_DIM=1536" in msg for msg in warning_messages)

    def test_warning_mentions_model_name(self, caplog):
        """WARNING содержит имя модели для упрощения диагностики."""
        provider = self._make_provider(dim=1536)
        provider._client.embeddings.create.return_value = self._make_openai_response([[0.1] * 384])
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            provider.embed(["text"])
        warning_messages = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
        assert any("nomic-embed-text" in msg for msg in warning_messages)

    def test_warning_suggests_correct_dim(self, caplog):
        """WARNING подсказывает правильное значение EMBEDDING_DIM для исправления."""
        provider = self._make_provider(dim=1536)
        actual_dim = 512
        provider._client.embeddings.create.return_value = self._make_openai_response([[0.0] * actual_dim])
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            provider.embed(["text"])
        warning_messages = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
        assert any(f"EMBEDDING_DIM={actual_dim}" in msg for msg in warning_messages)

    def test_no_warning_on_empty_response(self, caplog):
        """При пустом ответе (0 векторов) предупреждение не логируется."""
        provider = self._make_provider(dim=1536)
        provider._client.embeddings.create.return_value = self._make_openai_response([])
        provider._client.embeddings.create.return_value.usage = MagicMock(prompt_tokens=0)
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            result = provider.embed([])
        assert result.vectors == []
        assert not any("EMBEDDING_DIM" in r.getMessage() for r in caplog.records)

    def test_vectors_still_returned_despite_dim_mismatch(self, caplog):
        """Несмотря на предупреждение, метод возвращает векторы от API без изменений."""
        provider = self._make_provider(dim=1536)
        actual_vector = [float(i) for i in range(768)]
        provider._client.embeddings.create.return_value = self._make_openai_response([actual_vector])
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            result = provider.embed(["test"])
        assert result.vectors[0] == actual_vector

    def test_tokens_returned_correctly_with_dim_mismatch(self, caplog):
        """tokens_input возвращается корректно даже при несоответствии размерности."""
        provider = self._make_provider(dim=1536)
        response = self._make_openai_response([[0.1] * 768])
        response.usage.prompt_tokens = 42
        provider._client.embeddings.create.return_value = response
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            result = provider.embed(["text"])
        assert result.tokens_input == 42

    def test_warning_logged_once_per_embed_call(self, caplog):
        """Предупреждение логируется один раз на вызов embed(), независимо от числа векторов."""
        provider = self._make_provider(dim=1536)
        provider._client.embeddings.create.return_value = self._make_openai_response(
            [[0.1] * 768, [0.2] * 768, [0.3] * 768]
        )
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            provider.embed(["a", "b", "c"])
        warning_count = sum(1 for r in caplog.records if r.levelname == "WARNING" and "EMBEDDING_DIM" in r.getMessage())
        assert warning_count == 1


# ---------------------------------------------------------------------------
# get_embedding_provider() — auto-resolution for all four AI providers
# ---------------------------------------------------------------------------


class TestGetEmbeddingProviderAutoResolution:
    """
    Проверяет, что EMBEDDING_PROVIDER=auto корректно резолвится
    для всех четырёх значений AI_PROVIDER и что явные значения тоже работают.
    """

    def _patch_settings(self, **kwargs):
        from electronics_network.config import app_settings

        defaults = {
            "embedding_provider": "auto",
            "embedding_model": "text-embedding-3-small",
            "embedding_dim": 1536,
            "ai_provider": "openai",
            "openai_api_key": "sk-test",
            "local_llm_base_url": "http://localhost:1234/v1",
            "local_llm_api_key": "lm-studio",
            "yandex_api_key": "yandex-key",
            "yandex_folder_id": "folder-id",
            "gigachat_credentials": "gigachat-creds",
            "embedding_retry_attempts": 3,
            "embedding_retry_backoff_base": 1.0,
        }
        defaults.update(kwargs)
        return patch.multiple(app_settings, **defaults)

    def test_auto_with_openai_returns_openai_provider(self):
        with (
            self._patch_settings(ai_provider="openai"),
            patch("ai_assistant.providers.embeddings.OpenAIEmbeddingProvider") as mock_cls,
        ):
            mock_cls.return_value = MagicMock(dim=1536)
            result = get_embedding_provider()
        mock_cls.assert_called_once()
        assert result is mock_cls.return_value

    def test_auto_with_openai_compatible_returns_compatible_provider(self):
        with (
            self._patch_settings(ai_provider="openai_compatible"),
            patch("ai_assistant.providers.embeddings.OpenAICompatibleEmbeddingProvider") as mock_cls,
        ):
            mock_cls.return_value = MagicMock(dim=1536)
            result = get_embedding_provider()
        mock_cls.assert_called_once()
        assert result is mock_cls.return_value

    def test_auto_with_yandexgpt_returns_yandex_provider(self):
        with (
            self._patch_settings(ai_provider="yandexgpt"),
            patch("ai_assistant.providers.embeddings.YandexEmbeddingProvider") as mock_cls,
        ):
            mock_cls.return_value = MagicMock(dim=1536)
            result = get_embedding_provider()
        mock_cls.assert_called_once()
        assert result is mock_cls.return_value

    def test_auto_with_gigachat_returns_gigachat_provider(self):
        with (
            self._patch_settings(ai_provider="gigachat"),
            patch("ai_assistant.providers.embeddings.GigaChatEmbeddingProvider") as mock_cls,
        ):
            mock_cls.return_value = MagicMock(dim=1536)
            result = get_embedding_provider()
        mock_cls.assert_called_once()
        assert result is mock_cls.return_value

    def test_explicit_yandexgpt_embedding_provider(self):
        with (
            self._patch_settings(
                ai_provider="openai",
                embedding_provider="yandexgpt",
            ),
            patch("ai_assistant.providers.embeddings.YandexEmbeddingProvider") as mock_cls,
        ):
            mock_cls.return_value = MagicMock(dim=1536)
            result = get_embedding_provider()
        mock_cls.assert_called_once()
        assert result is mock_cls.return_value

    def test_explicit_gigachat_embedding_provider(self):
        with (
            self._patch_settings(
                ai_provider="openai",
                embedding_provider="gigachat",
            ),
            patch("ai_assistant.providers.embeddings.GigaChatEmbeddingProvider") as mock_cls,
        ):
            mock_cls.return_value = MagicMock(dim=1536)
            result = get_embedding_provider()
        mock_cls.assert_called_once()
        assert result is mock_cls.return_value

    def test_explicit_fake_overrides_yandexgpt_ai_provider(self):
        with self._patch_settings(
            ai_provider="yandexgpt",
            embedding_provider="fake",
        ):
            result = get_embedding_provider()
        assert isinstance(result, FakeEmbeddingProvider)

    def test_unknown_provider_raises_value_error(self):
        with (
            self._patch_settings(embedding_provider="unknown_provider"),
            pytest.raises(ValueError, match="Неизвестный EMBEDDING_PROVIDER"),
        ):
            get_embedding_provider()

    def test_yandex_provider_receives_correct_credentials(self):
        with (
            self._patch_settings(
                ai_provider="yandexgpt",
                yandex_api_key="my-yandex-key",
                yandex_folder_id="my-folder",
                embedding_dim=256,
                embedding_retry_attempts=3,
                embedding_retry_backoff_base=1.0,
            ),
            patch("ai_assistant.providers.embeddings.YandexEmbeddingProvider") as mock_cls,
        ):
            mock_cls.return_value = MagicMock(dim=256)
            get_embedding_provider()
        mock_cls.assert_called_once_with(
            api_key="my-yandex-key",
            folder_id="my-folder",
            dim=256,
            retry_attempts=3,
            retry_backoff_base=1.0,
        )

    def test_gigachat_provider_receives_correct_credentials(self):
        with (
            self._patch_settings(
                ai_provider="gigachat",
                gigachat_credentials="my-gigachat-creds",
                embedding_dim=1024,
                embedding_retry_attempts=3,
                embedding_retry_backoff_base=1.0,
            ),
            patch("ai_assistant.providers.embeddings.GigaChatEmbeddingProvider") as mock_cls,
        ):
            mock_cls.return_value = MagicMock(dim=1024)
            get_embedding_provider()
        mock_cls.assert_called_once_with(
            credentials="my-gigachat-creds",
            dim=1024,
            retry_attempts=3,
            retry_backoff_base=1.0,
        )

    def test_retry_config_passed_to_yandex_provider(self):
        """EMBEDDING_RETRY_ATTEMPTS и EMBEDDING_RETRY_BACKOFF_BASE передаются провайдеру."""
        with (
            self._patch_settings(
                ai_provider="yandexgpt",
                embedding_retry_attempts=5,
                embedding_retry_backoff_base=2.0,
            ),
            patch("ai_assistant.providers.embeddings.YandexEmbeddingProvider") as mock_cls,
        ):
            mock_cls.return_value = MagicMock(dim=1536)
            get_embedding_provider()
        _, kwargs = mock_cls.call_args
        assert kwargs["retry_attempts"] == 5
        assert kwargs["retry_backoff_base"] == 2.0

    def test_retry_config_passed_to_gigachat_provider(self):
        """EMBEDDING_RETRY_ATTEMPTS и EMBEDDING_RETRY_BACKOFF_BASE передаются GigaChat-провайдеру."""
        with (
            self._patch_settings(
                ai_provider="gigachat",
                embedding_retry_attempts=4,
                embedding_retry_backoff_base=0.5,
            ),
            patch("ai_assistant.providers.embeddings.GigaChatEmbeddingProvider") as mock_cls,
        ):
            mock_cls.return_value = MagicMock(dim=1024)
            get_embedding_provider()
        _, kwargs = mock_cls.call_args
        assert kwargs["retry_attempts"] == 4
        assert kwargs["retry_backoff_base"] == 0.5


# ---------------------------------------------------------------------------
# native_dim class attributes
# ---------------------------------------------------------------------------


class TestNativeDimAttributes:
    def test_yandex_native_dim_is_256(self):
        assert YandexEmbeddingProvider.native_dim == 256

    def test_gigachat_native_dim_is_1024(self):
        assert GigaChatEmbeddingProvider.native_dim == 1024

    def test_openai_model_dims_registry_contains_known_models(self):
        assert _OPENAI_MODEL_DIMS["text-embedding-ada-002"] == 1536
        assert _OPENAI_MODEL_DIMS["text-embedding-3-small"] == 1536
        assert _OPENAI_MODEL_DIMS["text-embedding-3-large"] == 3072

    def test_openai_provider_native_dim_known_model(self):
        with patch("openai.OpenAI"):
            provider = OpenAIEmbeddingProvider(
                api_key="sk-test",
                model="text-embedding-3-small",
                dim=1536,
            )
        assert provider.native_dim == 1536

    def test_openai_provider_native_dim_large_model(self):
        with patch("openai.OpenAI"):
            provider = OpenAIEmbeddingProvider(
                api_key="sk-test",
                model="text-embedding-3-large",
                dim=3072,
            )
        assert provider.native_dim == 3072

    def test_openai_provider_native_dim_unknown_model_returns_none(self):
        with patch("openai.OpenAI"):
            provider = OpenAIEmbeddingProvider(
                api_key="sk-test",
                model="some-custom-model",
                dim=512,
            )
        assert provider.native_dim is None

    def test_openai_compatible_provider_native_dim_known_model(self):
        with patch("openai.OpenAI"):
            provider = OpenAICompatibleEmbeddingProvider(
                base_url="http://localhost:1234/v1",
                model="text-embedding-ada-002",
                dim=1536,
            )
        assert provider.native_dim == 1536

    def test_openai_compatible_provider_native_dim_unknown_model_returns_none(self):
        with patch("openai.OpenAI"):
            provider = OpenAICompatibleEmbeddingProvider(
                base_url="http://localhost:1234/v1",
                model="nomic-embed-text",
                dim=768,
            )
        assert provider.native_dim is None


# ---------------------------------------------------------------------------
# _warn_if_dim_mismatch helper
# ---------------------------------------------------------------------------


class TestWarnIfDimMismatch:
    def test_no_warning_when_dims_match(self, caplog):
        provider = MagicMock(spec=["native_dim"])
        provider.native_dim = 256
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            _warn_if_dim_mismatch(provider, 256)
        assert caplog.records == []

    def test_warning_emitted_when_dims_differ(self, caplog):
        provider = MagicMock(spec=["native_dim"])
        provider.native_dim = 256
        type(provider).__name__ = "YandexEmbeddingProvider"
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            _warn_if_dim_mismatch(provider, 1536)
        assert len(caplog.records) == 1
        msg = caplog.records[0].getMessage()
        assert "YandexEmbeddingProvider" in msg
        assert "256" in msg
        assert "EMBEDDING_DIM=1536" in msg
        assert "Set EMBEDDING_DIM=256" in msg

    def test_no_warning_when_provider_has_no_native_dim(self, caplog):
        provider = MagicMock(spec=[])
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            _warn_if_dim_mismatch(provider, 1536)
        assert caplog.records == []


# ---------------------------------------------------------------------------
# get_embedding_provider() — warning integration tests
# ---------------------------------------------------------------------------


class TestGetEmbeddingProviderDimWarning:
    """
    Verify that get_embedding_provider() logs a warning when EMBEDDING_DIM
    doesn't match the native dimension of the selected provider.
    """

    def _patch_settings(self, **kwargs):
        from electronics_network.config import app_settings

        defaults = {
            "embedding_provider": "auto",
            "embedding_model": "text-embedding-3-small",
            "embedding_dim": 1536,
            "ai_provider": "openai",
            "openai_api_key": "sk-test",
            "local_llm_base_url": "http://localhost:1234/v1",
            "local_llm_api_key": "lm-studio",
            "yandex_api_key": "yandex-key",
            "yandex_folder_id": "folder-id",
            "gigachat_credentials": "gigachat-creds",
        }
        defaults.update(kwargs)
        return patch.multiple(app_settings, **defaults)

    def test_yandex_warns_when_embedding_dim_is_not_256(self, caplog):
        with (
            self._patch_settings(ai_provider="yandexgpt", embedding_dim=1536),
            caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"),
        ):
            get_embedding_provider()
        assert any(
            "YandexEmbeddingProvider" in r.getMessage()
            and "EMBEDDING_DIM=1536" in r.getMessage()
            and "Set EMBEDDING_DIM=256" in r.getMessage()
            for r in caplog.records
        )

    def test_yandex_no_warning_when_embedding_dim_is_256(self, caplog):
        with (
            self._patch_settings(ai_provider="yandexgpt", embedding_dim=256),
            caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"),
        ):
            get_embedding_provider()
        assert not any("YandexEmbeddingProvider" in r.getMessage() for r in caplog.records)

    def test_gigachat_warns_when_embedding_dim_is_not_1024(self, caplog):
        with (
            self._patch_settings(ai_provider="gigachat", embedding_dim=1536),
            caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"),
        ):
            get_embedding_provider()
        assert any(
            "GigaChatEmbeddingProvider" in r.getMessage()
            and "EMBEDDING_DIM=1536" in r.getMessage()
            and "Set EMBEDDING_DIM=1024" in r.getMessage()
            for r in caplog.records
        )

    def test_gigachat_no_warning_when_embedding_dim_is_1024(self, caplog):
        with (
            self._patch_settings(ai_provider="gigachat", embedding_dim=1024),
            caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"),
        ):
            get_embedding_provider()
        assert not any("GigaChatEmbeddingProvider" in r.getMessage() for r in caplog.records)


# ---------------------------------------------------------------------------
# _warn_if_dim_mismatch — prod vs dev behaviour
# ---------------------------------------------------------------------------


def _make_stub_provider(native_dim: int, class_name: str = "YandexEmbeddingProvider") -> object:
    """
    Create a lightweight stub provider with the given native_dim and class name.

    Uses ``type()`` to construct a fresh class per call so the class name
    is set on a dedicated class rather than mutating a shared MagicMock class.
    """
    return type(class_name, (), {"native_dim": native_dim})()


class TestWarnIfDimMismatchProdVsDev:
    """Verify prod raises ImproperlyConfigured; dev/preprod only warns."""

    def test_prod_raises_improperly_configured_on_mismatch(self):
        from django.core.exceptions import ImproperlyConfigured

        provider = _make_stub_provider(256)
        with pytest.raises(ImproperlyConfigured, match="EMBEDDING_DIM=1536"):
            _warn_if_dim_mismatch(provider, 1536, is_prod=True)

    def test_prod_error_message_contains_provider_name_and_native_dim(self):
        from django.core.exceptions import ImproperlyConfigured

        provider = _make_stub_provider(256, "YandexEmbeddingProvider")
        with pytest.raises(ImproperlyConfigured) as exc_info:
            _warn_if_dim_mismatch(provider, 1536, is_prod=True)
        msg = str(exc_info.value)
        assert "YandexEmbeddingProvider" in msg
        assert "256" in msg
        assert "EMBEDDING_DIM=1536" in msg
        assert "Set EMBEDDING_DIM=256" in msg

    def test_prod_no_exception_when_dims_match(self):
        provider = _make_stub_provider(256)
        _warn_if_dim_mismatch(provider, 256, is_prod=True)

    def test_dev_only_warns_not_raises(self, caplog):
        provider = _make_stub_provider(256, "YandexEmbeddingProvider")
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            _warn_if_dim_mismatch(provider, 1536, is_prod=False)
        assert len(caplog.records) == 1
        assert "EMBEDDING_DIM=1536" in caplog.records[0].getMessage()

    def test_default_is_dev_behaviour(self, caplog):
        """is_prod defaults to False — mismatch emits WARNING, not exception."""
        provider = _make_stub_provider(256, "YandexEmbeddingProvider")
        with caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"):
            _warn_if_dim_mismatch(provider, 1536)
        assert len(caplog.records) == 1

    def test_prod_no_raise_when_no_native_dim_attribute(self):
        """Providers without native_dim are not validated — no error in prod either."""
        provider = type("NoNativeDimProvider", (), {})()
        _warn_if_dim_mismatch(provider, 1536, is_prod=True)


# ---------------------------------------------------------------------------
# get_embedding_provider() — prod raises ImproperlyConfigured on dim mismatch
# ---------------------------------------------------------------------------


class TestGetEmbeddingProviderProdDimGuard:
    """
    In prod, get_embedding_provider() must raise ImproperlyConfigured when
    EMBEDDING_DIM doesn't match the provider's native dimension.
    In dev/preprod it must only warn.
    """

    def _patch_settings(self, **kwargs):
        from electronics_network.config import app_settings

        defaults = {
            "embedding_provider": "auto",
            "embedding_model": "text-embedding-3-small",
            "embedding_dim": 1536,
            "ai_provider": "openai",
            "openai_api_key": "sk-test",
            "local_llm_base_url": "http://localhost:1234/v1",
            "local_llm_api_key": "lm-studio",
            "yandex_api_key": "yandex-key",
            "yandex_folder_id": "folder-id",
            "gigachat_credentials": "gigachat-creds",
            "embedding_retry_attempts": 3,
            "embedding_retry_backoff_base": 1.0,
            "environment": "dev",
        }
        defaults.update(kwargs)
        return patch.multiple(app_settings, **defaults)

    def test_yandex_prod_raises_when_dim_mismatch(self):
        from django.core.exceptions import ImproperlyConfigured

        with (
            self._patch_settings(ai_provider="yandexgpt", embedding_dim=1536, environment="prod"),
            pytest.raises(ImproperlyConfigured, match="EMBEDDING_DIM=1536"),
        ):
            get_embedding_provider()

    def test_yandex_dev_only_warns_when_dim_mismatch(self, caplog):
        with (
            self._patch_settings(ai_provider="yandexgpt", embedding_dim=1536, environment="dev"),
            caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"),
        ):
            get_embedding_provider()
        assert any("EMBEDDING_DIM=1536" in r.getMessage() for r in caplog.records)

    def test_yandex_preprod_only_warns_when_dim_mismatch(self, caplog):
        with (
            self._patch_settings(ai_provider="yandexgpt", embedding_dim=1536, environment="preprod"),
            caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"),
        ):
            get_embedding_provider()
        assert any("EMBEDDING_DIM=1536" in r.getMessage() for r in caplog.records)

    def test_yandex_prod_no_exception_when_dim_matches(self):
        with self._patch_settings(ai_provider="yandexgpt", embedding_dim=256, environment="prod"):
            provider = get_embedding_provider()
        assert provider.dim == 256

    def test_gigachat_prod_raises_when_dim_mismatch(self):
        from django.core.exceptions import ImproperlyConfigured

        with (
            self._patch_settings(ai_provider="gigachat", embedding_dim=1536, environment="prod"),
            pytest.raises(ImproperlyConfigured, match="EMBEDDING_DIM=1536"),
        ):
            get_embedding_provider()

    def test_gigachat_dev_only_warns_when_dim_mismatch(self, caplog):
        with (
            self._patch_settings(ai_provider="gigachat", embedding_dim=1536, environment="dev"),
            caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"),
        ):
            get_embedding_provider()
        assert any("EMBEDDING_DIM=1536" in r.getMessage() for r in caplog.records)

    def test_gigachat_prod_no_exception_when_dim_matches(self):
        with self._patch_settings(ai_provider="gigachat", embedding_dim=1024, environment="prod"):
            provider = get_embedding_provider()
        assert provider.dim == 1024

    def test_openai_prod_raises_when_dim_mismatch_known_model(self):
        from django.core.exceptions import ImproperlyConfigured

        with (
            self._patch_settings(
                ai_provider="openai",
                embedding_model="text-embedding-3-large",
                embedding_dim=1536,
                environment="prod",
            ),
            patch("openai.OpenAI"),
            pytest.raises(ImproperlyConfigured, match="EMBEDDING_DIM=1536"),
        ):
            get_embedding_provider()

    def test_openai_dev_warns_when_dim_mismatch_known_model(self, caplog):
        with (
            self._patch_settings(
                ai_provider="openai",
                embedding_model="text-embedding-3-large",
                embedding_dim=1536,
                environment="dev",
            ),
            patch("openai.OpenAI"),
            caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"),
        ):
            get_embedding_provider()
        assert any("EMBEDDING_DIM=1536" in r.getMessage() for r in caplog.records)

    def test_openai_prod_no_exception_when_dim_matches(self):
        with (
            self._patch_settings(
                ai_provider="openai",
                embedding_model="text-embedding-3-small",
                embedding_dim=1536,
                environment="prod",
            ),
            patch("openai.OpenAI"),
        ):
            provider = get_embedding_provider()
        assert provider.dim == 1536

    def test_openai_prod_no_exception_unknown_model(self):
        """Unknown models are not in the registry — no prod guard triggered."""
        with (
            self._patch_settings(
                ai_provider="openai",
                embedding_model="custom-model-xyz",
                embedding_dim=512,
                environment="prod",
            ),
            patch("openai.OpenAI"),
        ):
            provider = get_embedding_provider()
        assert provider.dim == 512

    def test_openai_compatible_prod_raises_when_dim_mismatch_known_model(self):
        from django.core.exceptions import ImproperlyConfigured

        with (
            self._patch_settings(
                ai_provider="openai_compatible",
                embedding_model="text-embedding-3-small",
                embedding_dim=9999,
                environment="prod",
            ),
            patch("openai.OpenAI"),
            pytest.raises(ImproperlyConfigured, match="EMBEDDING_DIM=9999"),
        ):
            get_embedding_provider()

    def test_openai_compatible_dev_warns_when_dim_mismatch_known_model(self, caplog):
        with (
            self._patch_settings(
                ai_provider="openai_compatible",
                embedding_model="text-embedding-ada-002",
                embedding_dim=9999,
                environment="dev",
            ),
            patch("openai.OpenAI"),
            caplog.at_level("WARNING", logger="ai_assistant.providers.embeddings"),
        ):
            get_embedding_provider()
        assert any("EMBEDDING_DIM=9999" in r.getMessage() for r in caplog.records)

    def test_openai_compatible_prod_no_exception_unknown_model(self):
        """Unknown model (not in registry) — no prod guard triggered."""
        with (
            self._patch_settings(
                ai_provider="openai_compatible",
                embedding_model="nomic-embed-text",
                embedding_dim=768,
                environment="prod",
            ),
            patch("openai.OpenAI"),
        ):
            provider = get_embedding_provider()
        assert provider.dim == 768
