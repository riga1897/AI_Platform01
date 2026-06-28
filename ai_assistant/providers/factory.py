"""
Фабрика LLM-провайдеров.

Читает AI_PROVIDER и соответствующие ключи из AppSettings,
возвращает готовый провайдер, реализующий протокол LLMProvider.
"""

from __future__ import annotations

import logging

from ai_assistant.providers.base import LLMProvider
from ai_assistant.providers.gigachat_provider import GigaChatProvider
from ai_assistant.providers.openai_compatible_provider import OpenAICompatibleProvider
from ai_assistant.providers.openai_provider import OpenAIProvider
from ai_assistant.providers.yandexgpt_provider import YandexGPTProvider

logger = logging.getLogger(__name__)

_PLACEHOLDER_API_KEY = "lm-studio"
_LOCALHOST_PREFIXES = ("http://localhost", "http://127.0.0.1", "https://localhost", "https://127.0.0.1")


def _is_placeholder_key_with_remote_url(api_key: str, base_url: str) -> bool:
    """
    Вернуть True, если api_key — заглушка «lm-studio», а base_url указывает
    не на localhost/127.0.0.1. В этом случае удалённый провайдер (Groq, OpenRouter
    и др.) вернёт 401, и пользователь увидит только 503 от AI-эндпоинта.
    """
    if api_key != _PLACEHOLDER_API_KEY:
        return False
    return not base_url.startswith(_LOCALHOST_PREFIXES)


def get_llm_provider() -> LLMProvider:
    """
    Создать и вернуть провайдер, выбранный через AI_PROVIDER.

    Поддерживаемые значения: openai, yandexgpt, gigachat, openai_compatible.
    При неизвестном значении — ValueError.
    """
    from electronics_network.config import app_settings

    provider = app_settings.ai_provider

    if provider == "openai":
        return OpenAIProvider(api_key=app_settings.openai_api_key)

    if provider == "yandexgpt":
        return YandexGPTProvider(
            api_key=app_settings.yandex_api_key,
            folder_id=app_settings.yandex_folder_id,
            retry_attempts=app_settings.llm_retry_attempts,
            retry_backoff_base=app_settings.llm_retry_backoff_base,
        )

    if provider == "gigachat":
        return GigaChatProvider(
            credentials=app_settings.gigachat_credentials,
            retry_attempts=app_settings.llm_retry_attempts,
            retry_backoff_base=app_settings.llm_retry_backoff_base,
        )

    if provider == "openai_compatible":
        api_key = app_settings.local_llm_api_key
        base_url = app_settings.local_llm_base_url
        if _is_placeholder_key_with_remote_url(api_key, base_url):
            logger.warning(
                "AI_PROVIDER=openai_compatible: LOCAL_LLM_API_KEY is still the default "
                "placeholder 'lm-studio', but LOCAL_LLM_BASE_URL points to a remote host "
                "(%s). Remote providers such as Groq or OpenRouter will reject this key "
                "with HTTP 401. Set LOCAL_LLM_API_KEY to your actual API key.",
                base_url,
            )
        return OpenAICompatibleProvider(
            base_url=base_url,
            api_key=api_key,
            model=app_settings.local_llm_model,
        )

    raise ValueError(f"Неизвестный AI_PROVIDER: '{provider}'")
