"""
Throttle для всех AI-эндпоинтов.

Использует scope ``ai`` (env: ``THROTTLE_AI``, дефолт ``60/hour``),
зарегистрированный в ``REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']`` в
``electronics_network/settings.py``.

Применяется к: ``/ai/ping/``, ``/ai/chat/``, ``/ai/shopping-advice/``,
``/ai/generate-product-description/``, ``/ai/demand-forecast/``,
``/ai/rag/ask/``, ``/ai/rag/search/``, ``/ai/system-instructions/``.
Каждый аутентифицированный пользователь получает свой счётчик; для
анонимов — единый счётчик «anon-ai».
"""

from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle


class AIRateThrottle(SimpleRateThrottle):
    """Per-user rate limit для AI-эндпоинтов (scope=ai)."""

    scope = "ai"

    def get_cache_key(self, request, view) -> str | None:
        if request.user and request.user.is_authenticated:
            ident: str | int = request.user.pk
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
