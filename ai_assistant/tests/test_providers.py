"""
Тесты для LLM-провайдеров и фабрики get_llm_provider().

Все HTTP/SDK-вызовы замокированы — реальные сетевые запросы не выполняются.
"""

from __future__ import annotations

import json
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from ai_assistant.providers.base import LLMResponse
from ai_assistant.providers.factory import get_llm_provider
from ai_assistant.providers.gigachat_provider import GigaChatProvider
from ai_assistant.providers.openai_compatible_provider import OpenAICompatibleProvider
from ai_assistant.providers.openai_provider import OpenAIProvider
from ai_assistant.providers.retry import RetryExhaustedError
from ai_assistant.providers.yandexgpt_provider import YandexGPTProvider

# ---------------------------------------------------------------------------
# LLMResponse dataclass
# ---------------------------------------------------------------------------


class TestLLMResponse:
    def test_defaults(self):
        resp = LLMResponse(content="hello")
        assert resp.content == "hello"
        assert resp.tokens_input == 0
        assert resp.tokens_output == 0
        assert resp.cost_usd == 0.0

    def test_explicit_values(self):
        resp = LLMResponse(content="hi", tokens_input=10, tokens_output=5, cost_usd=0.001)
        assert resp.tokens_input == 10
        assert resp.tokens_output == 5
        assert resp.cost_usd == 0.001


# ---------------------------------------------------------------------------
# OpenAIProvider
# ---------------------------------------------------------------------------


def _make_openai_response(content: str = "pong", prompt_tokens: int = 3, completion_tokens: int = 2):
    """Создаёт mock-ответ, аналогичный openai.ChatCompletion."""
    usage = MagicMock()
    usage.prompt_tokens = prompt_tokens
    usage.completion_tokens = completion_tokens

    message = MagicMock()
    message.content = content

    choice = MagicMock()
    choice.message = message

    response = MagicMock()
    response.choices = [choice]
    response.usage = usage
    return response


class TestOpenAIProvider:
    def test_chat_basic(self):
        with patch("ai_assistant.providers.openai_provider.OpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.chat.completions.create.return_value = _make_openai_response("pong")

            provider = OpenAIProvider(api_key="sk-test")
            result = provider.chat([{"role": "user", "content": "ping"}])

        assert result.content == "pong"
        assert result.tokens_input == 3
        assert result.tokens_output == 2

    def test_chat_with_tools(self):
        with patch("ai_assistant.providers.openai_provider.OpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.chat.completions.create.return_value = _make_openai_response("ok")

            provider = OpenAIProvider(api_key="sk-test", model="gpt-4o")
            tools = [{"type": "function", "function": {"name": "test_fn"}}]
            result = provider.chat([{"role": "user", "content": "go"}], tools=tools)

        call_kwargs = mock_client.chat.completions.create.call_args[1]
        assert "tools" in call_kwargs
        assert result.content == "ok"

    def test_chat_no_usage(self):
        with patch("ai_assistant.providers.openai_provider.OpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            resp = _make_openai_response()
            resp.usage = None
            mock_client.chat.completions.create.return_value = resp

            provider = OpenAIProvider(api_key="sk-test")
            result = provider.chat([{"role": "user", "content": "hi"}])

        assert result.tokens_input == 0
        assert result.tokens_output == 0

    def test_chat_none_content(self):
        with patch("ai_assistant.providers.openai_provider.OpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            resp = _make_openai_response(content=None)
            mock_client.chat.completions.create.return_value = resp

            provider = OpenAIProvider(api_key="sk-test")
            result = provider.chat([{"role": "user", "content": "hi"}])

        assert result.content == ""


# ---------------------------------------------------------------------------
# OpenAICompatibleProvider
# ---------------------------------------------------------------------------


class TestOpenAICompatibleProvider:
    def test_chat_basic(self):
        with patch("ai_assistant.providers.openai_compatible_provider.OpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.chat.completions.create.return_value = _make_openai_response("compat-pong")

            provider = OpenAICompatibleProvider(base_url="http://localhost:1234/v1")
            result = provider.chat([{"role": "user", "content": "ping"}])

        assert result.content == "compat-pong"
        mock_cls.assert_called_once_with(api_key="lm-studio", base_url="http://localhost:1234/v1")

    def test_chat_with_tools(self):
        with patch("ai_assistant.providers.openai_compatible_provider.OpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.chat.completions.create.return_value = _make_openai_response("tool-resp")

            provider = OpenAICompatibleProvider(base_url="http://localhost:1234/v1", model="my-model")
            tools = [{"type": "function"}]
            result = provider.chat([{"role": "user", "content": "go"}], tools=tools)

        call_kwargs = mock_client.chat.completions.create.call_args[1]
        assert "tools" in call_kwargs
        assert result.content == "tool-resp"

    def test_chat_no_usage(self):
        with patch("ai_assistant.providers.openai_compatible_provider.OpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            resp = _make_openai_response()
            resp.usage = None
            mock_client.chat.completions.create.return_value = resp

            provider = OpenAICompatibleProvider(base_url="http://localhost/v1", api_key="custom")
            result = provider.chat([{"role": "user", "content": "hi"}])

        assert result.tokens_input == 0
        assert result.tokens_output == 0

    def test_chat_none_content(self):
        with patch("ai_assistant.providers.openai_compatible_provider.OpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            resp = _make_openai_response(content=None)
            mock_client.chat.completions.create.return_value = resp

            provider = OpenAICompatibleProvider(base_url="http://localhost/v1")
            result = provider.chat([{"role": "user", "content": "hi"}])

        assert result.content == ""


# ---------------------------------------------------------------------------
# YandexGPTProvider
# ---------------------------------------------------------------------------


def _yandex_response_bytes(text: str = "pong", input_tokens: int = 3, completion_tokens: int = 2) -> bytes:
    data = {
        "result": {
            "alternatives": [{"message": {"text": text}, "status": "ALTERNATIVE_STATUS_FINAL"}],
            "usage": {
                "inputTextTokens": str(input_tokens),
                "completionTokens": str(completion_tokens),
                "totalTokens": str(input_tokens + completion_tokens),
            },
        }
    }
    return json.dumps(data).encode()


class TestYandexGPTProvider:
    def test_chat_basic(self):
        mock_resp = MagicMock()
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_resp.read.return_value = _yandex_response_bytes("yandex-pong", 5, 4)

        with patch("ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen", return_value=mock_resp):
            provider = YandexGPTProvider(api_key="y-key", folder_id="folder123")
            result = provider.chat([{"role": "user", "content": "ping"}])

        assert result.content == "yandex-pong"
        assert result.tokens_input == 5
        assert result.tokens_output == 4

    def test_chat_no_alternatives(self):
        data = {"result": {"alternatives": [], "usage": {}}}
        mock_resp = MagicMock()
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_resp.read.return_value = json.dumps(data).encode()

        with patch("ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen", return_value=mock_resp):
            provider = YandexGPTProvider(api_key="y-key", folder_id="folder123", model="yandexgpt")
            result = provider.chat([{"role": "user", "content": "hi"}])

        assert result.content == ""
        assert result.tokens_input == 0

    def test_model_uri(self):
        provider = YandexGPTProvider(api_key="k", folder_id="f", model="yandexgpt-lite")
        assert provider._model_uri() == "gpt://f/yandexgpt-lite/latest"

    def test_chat_with_tools_ignored(self):
        mock_resp = MagicMock()
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_resp.read.return_value = _yandex_response_bytes("ok")

        with patch("ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen", return_value=mock_resp):
            provider = YandexGPTProvider(api_key="k", folder_id="f")
            result = provider.chat([{"role": "user", "content": "go"}], tools=[{"name": "t"}])

        assert result.content == "ok"


# ---------------------------------------------------------------------------
# GigaChatProvider
# ---------------------------------------------------------------------------


def _make_urlopen_mock(response_bytes: bytes):
    mock_resp = MagicMock()
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)
    mock_resp.read.return_value = response_bytes
    return mock_resp


_OAUTH_RESPONSE = json.dumps({"access_token": "giga-token-abc"}).encode()
_CHAT_RESPONSE = json.dumps(
    {
        "choices": [{"message": {"content": "giga-pong"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 4, "completion_tokens": 3, "total_tokens": 7},
    }
).encode()


class TestGigaChatProvider:
    def test_chat_basic(self):
        oauth_mock = _make_urlopen_mock(_OAUTH_RESPONSE)
        chat_mock = _make_urlopen_mock(_CHAT_RESPONSE)

        with patch(
            "ai_assistant.providers.gigachat_provider.urllib.request.urlopen",
            side_effect=[oauth_mock, chat_mock],
        ):
            provider = GigaChatProvider(credentials="base64creds==")
            result = provider.chat([{"role": "user", "content": "ping"}])

        assert result.content == "giga-pong"
        assert result.tokens_input == 4
        assert result.tokens_output == 3

    def test_default_verify_ssl_is_true(self):
        provider = GigaChatProvider(credentials="creds")
        assert provider._verify_ssl is True

    def test_chat_with_tools(self):
        oauth_mock = _make_urlopen_mock(_OAUTH_RESPONSE)
        chat_mock = _make_urlopen_mock(_CHAT_RESPONSE)

        with patch(
            "ai_assistant.providers.gigachat_provider.urllib.request.urlopen",
            side_effect=[oauth_mock, chat_mock],
        ):
            provider = GigaChatProvider(credentials="creds", model="GigaChat-Pro")
            tools = [{"name": "my_fn"}]
            result = provider.chat([{"role": "user", "content": "go"}], tools=tools)

        assert result.content == "giga-pong"

    def test_chat_no_choices(self):
        empty_chat = json.dumps({"choices": [], "usage": {}}).encode()
        oauth_mock = _make_urlopen_mock(_OAUTH_RESPONSE)
        chat_mock = _make_urlopen_mock(empty_chat)

        with patch(
            "ai_assistant.providers.gigachat_provider.urllib.request.urlopen",
            side_effect=[oauth_mock, chat_mock],
        ):
            provider = GigaChatProvider(credentials="creds")
            result = provider.chat([{"role": "user", "content": "hi"}])

        assert result.content == ""

    def test_verify_ssl_true_uses_create_default_context(self):
        oauth_mock = _make_urlopen_mock(_OAUTH_RESPONSE)
        chat_mock = _make_urlopen_mock(_CHAT_RESPONSE)

        with (
            patch(
                "ai_assistant.providers.gigachat_provider.urllib.request.urlopen",
                side_effect=[oauth_mock, chat_mock],
            ),
            patch("ai_assistant.providers.gigachat_provider.ssl.create_default_context") as mock_ssl,
        ):
            mock_ssl.return_value = MagicMock()
            provider = GigaChatProvider(credentials="creds", verify_ssl=True)
            provider.chat([{"role": "user", "content": "ping"}])

        assert mock_ssl.call_count == 2

    def test_verify_ssl_false_uses_insecure_context(self):
        import ssl as ssl_module

        from ai_assistant.providers.gigachat_provider import _make_ssl_context

        ctx = _make_ssl_context(False)
        assert ctx.verify_mode == ssl_module.CERT_NONE
        assert ctx.check_hostname is False

    def test_make_ssl_context_true_returns_default(self):
        from ai_assistant.providers.gigachat_provider import _make_ssl_context

        with patch("ai_assistant.providers.gigachat_provider.ssl.create_default_context") as mock_ctx:
            mock_ctx.return_value = MagicMock()
            result = _make_ssl_context(True)

        mock_ctx.assert_called_once()
        assert result is mock_ctx.return_value


# ---------------------------------------------------------------------------
# Factory: get_llm_provider()
# ---------------------------------------------------------------------------


class TestGetLLMProvider:
    def _patch_settings(self, **kwargs):
        from electronics_network.config import app_settings

        defaults = {
            "ai_provider": "openai",
            "openai_api_key": "sk-test",
            "yandex_api_key": "ykey",
            "yandex_folder_id": "yfolder",
            "gigachat_credentials": "gcreds",
            "local_llm_base_url": "http://localhost:1234/v1",
            "local_llm_api_key": "lm-studio",
            "local_llm_model": "local-model",
            "llm_retry_attempts": 3,
            "llm_retry_backoff_base": 1.0,
        }
        defaults.update(kwargs)
        return patch.multiple(app_settings, **defaults)

    def test_openai_provider(self):
        with patch("ai_assistant.providers.openai_provider.OpenAI"), self._patch_settings(ai_provider="openai"):
            p = get_llm_provider()
        assert isinstance(p, OpenAIProvider)

    def test_yandexgpt_provider(self):
        with self._patch_settings(ai_provider="yandexgpt"):
            p = get_llm_provider()
        assert isinstance(p, YandexGPTProvider)

    def test_gigachat_provider(self):
        with self._patch_settings(ai_provider="gigachat"):
            p = get_llm_provider()
        assert isinstance(p, GigaChatProvider)

    def test_openai_compatible_provider(self):
        with (
            patch("ai_assistant.providers.openai_compatible_provider.OpenAI"),
            self._patch_settings(ai_provider="openai_compatible"),
        ):
            p = get_llm_provider()
        assert isinstance(p, OpenAICompatibleProvider)

    def test_openai_compatible_passes_api_key_and_model_from_config(self):
        """Factory must forward local_llm_api_key and local_llm_model to the provider."""
        with (
            patch("ai_assistant.providers.openai_compatible_provider.OpenAI") as mock_openai_cls,
            self._patch_settings(
                ai_provider="openai_compatible",
                local_llm_base_url="https://api.groq.com/openai/v1",
                local_llm_api_key="gsk_testkey",
                local_llm_model="llama-3.3-70b-versatile",
            ),
        ):
            p = get_llm_provider()

        assert isinstance(p, OpenAICompatibleProvider)
        assert p.model == "llama-3.3-70b-versatile"
        mock_openai_cls.assert_called_once_with(
            api_key="gsk_testkey",
            base_url="https://api.groq.com/openai/v1",
        )

    def test_openai_compatible_defaults_unchanged_for_lm_studio(self):
        """Users without new env vars get LM Studio-compatible defaults (no breakage)."""
        with (
            patch("ai_assistant.providers.openai_compatible_provider.OpenAI") as mock_openai_cls,
            self._patch_settings(
                ai_provider="openai_compatible",
                local_llm_base_url="http://localhost:1234/v1",
                local_llm_api_key="lm-studio",
                local_llm_model="local-model",
            ),
        ):
            p = get_llm_provider()

        assert p.model == "local-model"
        mock_openai_cls.assert_called_once_with(
            api_key="lm-studio",
            base_url="http://localhost:1234/v1",
        )

    def test_unknown_provider_raises(self):
        from electronics_network.config import app_settings

        with (
            patch.object(app_settings, "ai_provider", "unknown_llm"),
            pytest.raises(ValueError, match="unknown_llm"),
        ):
            get_llm_provider()

    def test_yandexgpt_provider_receives_retry_config_from_settings(self):
        """Factory forwards llm_retry_attempts / llm_retry_backoff_base to YandexGPTProvider."""
        with self._patch_settings(
            ai_provider="yandexgpt",
            llm_retry_attempts=5,
            llm_retry_backoff_base=2.0,
        ):
            p = get_llm_provider()

        assert isinstance(p, YandexGPTProvider)
        assert p._retry_attempts == 5
        assert p._retry_backoff_base == 2.0

    def test_gigachat_provider_receives_retry_config_from_settings(self):
        """Factory forwards llm_retry_attempts / llm_retry_backoff_base to GigaChatProvider."""
        with self._patch_settings(
            ai_provider="gigachat",
            llm_retry_attempts=4,
            llm_retry_backoff_base=0.5,
        ):
            p = get_llm_provider()

        assert isinstance(p, GigaChatProvider)
        assert p._retry_attempts == 4
        assert p._retry_backoff_base == 0.5


# ---------------------------------------------------------------------------
# _is_placeholder_key_with_remote_url helper
# ---------------------------------------------------------------------------


class TestIsPlaceholderKeyWithRemoteUrl:
    """Unit tests for the factory helper that detects the lm-studio placeholder key."""

    def _check(self, api_key: str, base_url: str) -> bool:
        from ai_assistant.providers.factory import _is_placeholder_key_with_remote_url

        return _is_placeholder_key_with_remote_url(api_key, base_url)

    def test_placeholder_key_with_remote_url_returns_true(self):
        assert self._check("lm-studio", "https://api.groq.com/openai/v1") is True

    def test_placeholder_key_with_openrouter_url_returns_true(self):
        assert self._check("lm-studio", "https://openrouter.ai/api/v1") is True

    def test_real_key_with_remote_url_returns_false(self):
        assert self._check("gsk_real_api_key_123", "https://api.groq.com/openai/v1") is False

    def test_placeholder_key_with_localhost_http_returns_false(self):
        assert self._check("lm-studio", "http://localhost:1234/v1") is False

    def test_placeholder_key_with_127_0_0_1_returns_false(self):
        assert self._check("lm-studio", "http://127.0.0.1:1234/v1") is False

    def test_placeholder_key_with_localhost_https_returns_false(self):
        assert self._check("lm-studio", "https://localhost:1234/v1") is False

    def test_empty_key_with_remote_url_returns_false(self):
        assert self._check("", "https://api.groq.com/openai/v1") is False


# ---------------------------------------------------------------------------
# get_llm_provider() — warning is emitted for placeholder key + remote URL
# ---------------------------------------------------------------------------


class TestGetLLMProviderPlaceholderWarning:
    """Factory emits a logger.warning when the placeholder key is used with a remote URL."""

    def _patch_settings(self, **kwargs):
        from electronics_network.config import app_settings

        defaults = {
            "ai_provider": "openai_compatible",
            "local_llm_base_url": "https://api.groq.com/openai/v1",
            "local_llm_api_key": "lm-studio",
            "local_llm_model": "llama-3.3-70b-versatile",
        }
        defaults.update(kwargs)
        return patch.multiple(app_settings, **defaults)

    def test_warning_logged_when_placeholder_key_remote_url(self, caplog):
        import logging

        with (
            patch("ai_assistant.providers.openai_compatible_provider.OpenAI"),
            self._patch_settings(),
            caplog.at_level(logging.WARNING, logger="ai_assistant.providers.factory"),
        ):
            get_llm_provider()

        assert any("lm-studio" in record.message for record in caplog.records)
        assert any("LOCAL_LLM_API_KEY" in record.message for record in caplog.records)

    def test_no_warning_when_real_key_remote_url(self, caplog):
        import logging

        with (
            patch("ai_assistant.providers.openai_compatible_provider.OpenAI"),
            self._patch_settings(local_llm_api_key="gsk_real_key_abc"),
            caplog.at_level(logging.WARNING, logger="ai_assistant.providers.factory"),
        ):
            get_llm_provider()

        assert not any("lm-studio" in record.message for record in caplog.records)

    def test_no_warning_when_placeholder_key_localhost(self, caplog):
        import logging

        with (
            patch("ai_assistant.providers.openai_compatible_provider.OpenAI"),
            self._patch_settings(local_llm_base_url="http://localhost:1234/v1"),
            caplog.at_level(logging.WARNING, logger="ai_assistant.providers.factory"),
        ):
            get_llm_provider()

        assert not any("lm-studio" in record.message for record in caplog.records)


# ---------------------------------------------------------------------------
# RetryExhaustedError — unit tests
# ---------------------------------------------------------------------------


class TestRetryExhaustedError:
    """Unit tests for the RetryExhaustedError exception class."""

    def test_attributes_are_stored(self):
        import urllib.error

        original = urllib.error.HTTPError(
            url="https://example.com", code=503, msg="Service Unavailable", hdrs=None, fp=None
        )
        err = RetryExhaustedError(attempts_made=3, last_error=original)
        assert err.attempts_made == 3
        assert err.last_error is original

    def test_str_contains_attempt_count(self):
        import urllib.error

        original = urllib.error.HTTPError(
            url="https://example.com", code=503, msg="Service Unavailable", hdrs=None, fp=None
        )
        err = RetryExhaustedError(attempts_made=2, last_error=original)
        assert "2" in str(err)

    def test_os_error_as_last_error(self):
        original = OSError("connection reset")
        err = RetryExhaustedError(attempts_made=1, last_error=original)
        assert err.attempts_made == 1
        assert err.last_error is original


# ---------------------------------------------------------------------------
# _call_with_retry — structured logging and RetryExhaustedError tests
# ---------------------------------------------------------------------------


def _make_http_error_for_retry(status_code: int, retry_after: str | None = None):
    from http.client import HTTPMessage

    headers = HTTPMessage()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError(
        url="https://example.com",
        code=status_code,
        msg=f"HTTP {status_code}",
        hdrs=headers,
        fp=None,
    )


class TestCallWithRetryStructuredLogging:
    """Tests that _call_with_retry emits structured log entries with the right fields."""

    def _call(self, fn, *, attempts=3, backoff_base=0.0, label="TestLabel"):
        from ai_assistant.providers.retry import _call_with_retry

        return _call_with_retry(fn, attempts=attempts, backoff_base=backoff_base, label=label)

    def test_retry_attempt_log_contains_structured_fields(self, caplog):
        import logging

        call_count = 0

        def fn():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise _make_http_error_for_retry(503)
            return "ok"

        with (
            patch("ai_assistant.providers.retry.time.sleep"),
            caplog.at_level(logging.WARNING, logger="ai_assistant.providers.retry"),
        ):
            result = self._call(fn, attempts=3, label="TestProvider")

        assert result == "ok"
        retry_records = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert retry_records, "Expected at least one WARNING log entry"
        record = retry_records[0]
        assert hasattr(record, "provider")
        assert record.provider == "TestProvider"
        assert hasattr(record, "http_status")
        assert record.http_status == 503
        assert hasattr(record, "attempt")
        assert record.attempt == 1
        assert hasattr(record, "attempts_total")
        assert record.attempts_total == 3
        assert hasattr(record, "delay_seconds")

    def test_exhausted_http_error_raises_retry_exhausted(self):
        from ai_assistant.providers.retry import RetryExhaustedError

        with (
            patch("ai_assistant.providers.retry.time.sleep"),
            pytest.raises(RetryExhaustedError) as exc_info,
        ):
            self._call(
                lambda: (_ for _ in ()).throw(_make_http_error_for_retry(503)),
                attempts=2,
                label="LLM",
            )

        err = exc_info.value
        assert err.attempts_made == 2
        assert isinstance(err.last_error, urllib.error.HTTPError)
        assert err.last_error.code == 503

    def test_exhausted_os_error_raises_retry_exhausted(self):
        from ai_assistant.providers.retry import RetryExhaustedError

        def fn():
            raise OSError("connection reset")

        with (
            patch("ai_assistant.providers.retry.time.sleep"),
            pytest.raises(RetryExhaustedError) as exc_info,
        ):
            self._call(fn, attempts=2, label="LLM")

        err = exc_info.value
        assert err.attempts_made == 2
        assert isinstance(err.last_error, OSError)

    def test_exhausted_logs_error_level_with_structured_fields(self, caplog):
        import logging

        def fn():
            raise _make_http_error_for_retry(503)

        with (
            patch("ai_assistant.providers.retry.time.sleep"),
            caplog.at_level(logging.ERROR, logger="ai_assistant.providers.retry"),
            pytest.raises(RetryExhaustedError),
        ):
            self._call(fn, attempts=2, label="MyProvider")

        error_records = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert error_records, "Expected at least one ERROR log entry on exhaustion"
        record = error_records[0]
        assert hasattr(record, "provider")
        assert record.provider == "MyProvider"
        assert hasattr(record, "attempts_made")
        assert record.attempts_made == 2

    def test_non_retryable_http_error_raises_immediately_not_wrapped(self):
        """Non-retryable HTTP 400 must propagate as-is, NOT wrapped in RetryExhaustedError."""
        from ai_assistant.providers.retry import RetryExhaustedError

        call_count = 0

        def fn():
            nonlocal call_count
            call_count += 1
            raise _make_http_error_for_retry(400)

        with pytest.raises(urllib.error.HTTPError) as exc_info:
            self._call(fn, attempts=3)

        assert call_count == 1
        assert exc_info.value.code == 400
        assert not isinstance(exc_info.value, RetryExhaustedError)

    def test_os_error_retry_warning_has_structured_fields(self, caplog):
        import logging

        call_count = 0

        def fn():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise OSError("timeout")
            return "recovered"

        with (
            patch("ai_assistant.providers.retry.time.sleep"),
            caplog.at_level(logging.WARNING, logger="ai_assistant.providers.retry"),
        ):
            result = self._call(fn, attempts=3, label="EmbedProvider")

        assert result == "recovered"
        retry_records = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert retry_records
        record = retry_records[0]
        assert hasattr(record, "provider")
        assert record.provider == "EmbedProvider"
        assert hasattr(record, "delay_seconds")


# ---------------------------------------------------------------------------
# Helpers shared by chat retry tests
# ---------------------------------------------------------------------------


def _make_http_error(status: int, retry_after: str | None = None):
    from http.client import HTTPMessage

    import urllib.error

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


# ---------------------------------------------------------------------------
# YandexGPTProvider — retry tests
# ---------------------------------------------------------------------------


class TestYandexGPTProviderRetry:
    """Тесты retry-логики для YandexGPTProvider.chat()."""

    def _make_provider(self, retry_attempts: int = 3, retry_backoff_base: float = 0.0):
        return YandexGPTProvider(
            api_key="y-key",
            folder_id="folder123",
            retry_attempts=retry_attempts,
            retry_backoff_base=retry_backoff_base,
        )

    def _success_mock(self, text: str = "pong"):
        import json

        mock_resp = MagicMock()
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        data = {
            "result": {
                "alternatives": [{"message": {"text": text}, "status": "ALTERNATIVE_STATUS_FINAL"}],
                "usage": {"inputTextTokens": "3", "completionTokens": "2", "totalTokens": "5"},
            }
        }
        mock_resp.read.return_value = json.dumps(data).encode()
        return mock_resp

    def test_transient_503_then_success(self):
        """503 on first attempt → retry → success."""
        p = self._make_provider()
        call_count = 0

        def fake_urlopen(req, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise _make_http_error(503)
            return self._success_mock("retry-ok")

        with (
            patch("ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            result = p.chat([{"role": "user", "content": "hi"}])

        assert result.content == "retry-ok"
        assert call_count == 2

    def test_429_respects_retry_after_header(self):
        """HTTP 429 with Retry-After → sleep duration taken from header."""
        p = self._make_provider(retry_attempts=3, retry_backoff_base=1.0)
        call_count = 0
        sleep_durations: list[float] = []

        def fake_urlopen(req, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise _make_http_error(429, retry_after="8")
            return self._success_mock("ok")

        with (
            patch("ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep", side_effect=sleep_durations.append),
        ):
            result = p.chat([{"role": "user", "content": "ping"}])

        assert sleep_durations == [8.0]
        assert result.content == "ok"

    def test_all_attempts_fail_raises(self):
        """All attempts exhausted → exception propagates."""
        p = self._make_provider(retry_attempts=2)

        with (
            patch(
                "ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen",
                side_effect=_make_http_error(503),
            ),
            patch("ai_assistant.providers.retry.time.sleep"),
            pytest.raises(Exception),
        ):
            p.chat([{"role": "user", "content": "hi"}])

    def test_non_retryable_error_raises_immediately(self):
        """Non-retryable HTTP 400 → raises immediately without retry."""
        p = self._make_provider(retry_attempts=3)
        call_count = 0

        def fake_urlopen(req, **kwargs):
            nonlocal call_count
            call_count += 1
            raise _make_http_error(400)

        with (
            patch("ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen", side_effect=fake_urlopen),
            pytest.raises(Exception),
        ):
            p.chat([{"role": "user", "content": "hi"}])

        assert call_count == 1

    def test_os_error_retried_then_success(self):
        """OSError (network reset) triggers retry."""
        p = self._make_provider(retry_attempts=3)
        call_count = 0

        def fake_urlopen(req, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise OSError("connection reset")
            return self._success_mock("recovered")

        with (
            patch("ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            result = p.chat([{"role": "user", "content": "test"}])

        assert result.content == "recovered"
        assert call_count == 2


# ---------------------------------------------------------------------------
# GigaChatProvider — retry tests
# ---------------------------------------------------------------------------


class TestGigaChatProviderRetry:
    """Тесты retry-логики для GigaChatProvider.chat()."""

    def _make_provider(self, retry_attempts: int = 3, retry_backoff_base: float = 0.0):
        return GigaChatProvider(
            credentials="base64creds==",
            verify_ssl=False,
            retry_attempts=retry_attempts,
            retry_backoff_base=retry_backoff_base,
        )

    def _oauth_mock(self):
        return _make_urlopen_mock(_OAUTH_RESPONSE)

    def _chat_mock(self):
        return _make_urlopen_mock(_CHAT_RESPONSE)

    def test_transient_503_on_oauth_then_success(self):
        """OAuth token fetch: 503 → retry → token obtained → chat succeeds."""
        p = self._make_provider()
        call_count = 0
        oauth_mock = self._oauth_mock()
        chat_mock = self._chat_mock()

        def fake_urlopen(req, context=None):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise _make_http_error(503)
            if call_count == 2:
                return oauth_mock
            return chat_mock

        with (
            patch("ai_assistant.providers.gigachat_provider.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            result = p.chat([{"role": "user", "content": "ping"}])

        assert result.content == "giga-pong"
        assert call_count == 3

    def test_transient_503_on_chat_then_success(self):
        """OAuth OK → chat 503 → retry → success."""
        p = self._make_provider()
        call_count = 0
        oauth_mock = self._oauth_mock()
        chat_mock = self._chat_mock()

        def fake_urlopen(req, context=None):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return oauth_mock
            if call_count == 2:
                raise _make_http_error(503)
            return chat_mock

        with (
            patch("ai_assistant.providers.gigachat_provider.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            result = p.chat([{"role": "user", "content": "ping"}])

        assert result.content == "giga-pong"
        assert call_count == 3

    def test_429_on_chat_respects_retry_after(self):
        """HTTP 429 with Retry-After on chat call → sleep uses header value."""
        p = self._make_provider(retry_attempts=3, retry_backoff_base=1.0)
        call_count = 0
        sleep_durations: list[float] = []
        oauth_mock = self._oauth_mock()
        chat_mock = self._chat_mock()

        def fake_urlopen(req, context=None):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return oauth_mock
            if call_count == 2:
                raise _make_http_error(429, retry_after="6")
            return chat_mock

        with (
            patch("ai_assistant.providers.gigachat_provider.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep", side_effect=sleep_durations.append),
        ):
            result = p.chat([{"role": "user", "content": "hi"}])

        assert sleep_durations == [6.0]
        assert result.content == "giga-pong"

    def test_all_attempts_fail_raises(self):
        """All chat attempts exhausted → exception propagates."""
        p = self._make_provider(retry_attempts=2)
        oauth_mock = self._oauth_mock()

        def fake_urlopen(req, context=None):
            if "oauth" in req.full_url:
                return oauth_mock
            raise _make_http_error(503)

        with (
            patch("ai_assistant.providers.gigachat_provider.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep"),
            pytest.raises(Exception),
        ):
            p.chat([{"role": "user", "content": "hi"}])

    def test_os_error_on_chat_retried_then_success(self):
        """OSError on chat call triggers retry."""
        p = self._make_provider(retry_attempts=3)
        call_count = 0
        oauth_mock = self._oauth_mock()
        chat_mock = self._chat_mock()

        def fake_urlopen(req, context=None):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return oauth_mock
            if call_count == 2:
                raise OSError("connection reset")
            return chat_mock

        with (
            patch("ai_assistant.providers.gigachat_provider.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            result = p.chat([{"role": "user", "content": "ping"}])

        assert result.content == "giga-pong"
        assert call_count == 3
