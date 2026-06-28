"""
Утилита повторных попыток для HTTP-вызовов к LLM/embedding-провайдерам.

_call_with_retry() используется как YandexGPT/GigaChat embedding-провайдерами,
так и YandexGPT/GigaChat LLM chat-провайдерами.
"""

from __future__ import annotations

import contextlib
import logging
import time
import urllib.error
from collections.abc import Callable
from typing import TypeVar

logger = logging.getLogger(__name__)

_T = TypeVar("_T")

_RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class RetryExhaustedError(Exception):
    """
    Поднимается, когда все попытки повторного вызова исчерпаны для
    *retryable*-ошибок (HTTP 429/5xx или OSError).

    Атрибуты:
        attempts_made: количество выполненных попыток (включая первую).
        last_error:    исключение последней неудавшейся попытки.
    """

    def __init__(self, attempts_made: int, last_error: Exception) -> None:
        self.attempts_made = attempts_made
        self.last_error = last_error
        super().__init__(f"All {attempts_made} attempt(s) exhausted: {last_error}")


def _call_with_retry(
    fn: Callable[[], _T],
    *,
    attempts: int,
    backoff_base: float,
    label: str = "HTTP",
) -> _T:
    """
    Выполнить fn() с повторными попытками при временных HTTP-ошибках.

    Логика:
    - Максимум `attempts` попыток (включая первую).
    - Экспоненциальная пауза: backoff_base * 2^(attempt-1) секунд.
    - При HTTP 429 пауза берётся из заголовка Retry-After (если присутствует),
      иначе используется рассчитанное значение.
    - Ошибки с кодами не из _RETRYABLE_STATUS поднимаются немедленно (без обёртки).
    - После исчерпания всех retryable-попыток поднимается RetryExhaustedError.
    - label — строка для логов (например, "Embedding" или "LLM").
    """
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except urllib.error.HTTPError as exc:
            http_status = exc.code
            if http_status not in _RETRYABLE_STATUS:
                raise

            if attempt == attempts:
                logger.error(
                    "%s HTTP %s — все %d попыт(ок) исчерпаны.",
                    label,
                    http_status,
                    attempts,
                    extra={
                        "provider": label,
                        "attempts_made": attempts,
                        "last_http_status": http_status,
                    },
                )
                raise RetryExhaustedError(attempts_made=attempts, last_error=exc) from exc

            retry_after: float | None = None
            if http_status == 429:
                raw = exc.headers.get("Retry-After") if exc.headers else None
                if raw is not None:
                    with contextlib.suppress(ValueError):
                        retry_after = float(raw)
            delay = retry_after if retry_after is not None else backoff_base * (2 ** (attempt - 1))
            logger.warning(
                "%s HTTP %s (attempt %d/%d). Повтор через %.1f с.",
                label,
                http_status,
                attempt,
                attempts,
                delay,
                extra={
                    "provider": label,
                    "attempt": attempt,
                    "attempts_total": attempts,
                    "http_status": http_status,
                    "delay_seconds": delay,
                },
            )
            time.sleep(delay)
            last_exc = exc
        except OSError as exc:
            if attempt == attempts:
                logger.error(
                    "%s network error — все %d попыт(ок) исчерпаны: %s",
                    label,
                    attempts,
                    exc,
                    extra={
                        "provider": label,
                        "attempts_made": attempts,
                        "last_error": str(exc),
                    },
                )
                raise RetryExhaustedError(attempts_made=attempts, last_error=exc) from exc

            delay = backoff_base * (2 ** (attempt - 1))
            logger.warning(
                "%s network error (attempt %d/%d): %s. Повтор через %.1f с.",
                label,
                attempt,
                attempts,
                exc,
                delay,
                extra={
                    "provider": label,
                    "attempt": attempt,
                    "attempts_total": attempts,
                    "delay_seconds": delay,
                },
            )
            time.sleep(delay)
            last_exc = exc

    raise RuntimeError("Retry loop exited without result") from last_exc  # pragma: no cover
