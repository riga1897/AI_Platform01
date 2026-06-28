"""
SPA catch-all view отдает собранный React index.html для frontend-маршрутов,
которые не совпали с собственными URL Django.

Django проверяет URL-паттерны по порядку: /admin/, /api/, /auth/ и другие
backend-маршруты обрабатываются до попадания в этот view.

В разработке ту же роль выполняет dev proxy Vite. Этот view нужен для
production-like режима, где gunicorn отдает API и собранную SPA с одного порта.

Важно для API-клиентов: неизвестные backend-like URL не должны маскироваться
SPA-страницей. Для API следует всегда использовать префикс /api/v1/.
"""

from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse

from electronics_network.config import app_settings

_BACKEND_PREFIXES = (
    "api/",
    "auth/",
    "admin/",
    "api-auth/",
    "healthz",
    "readyz",
    "worker-healthz",
)
_FRONTEND_ROUTE_PREFIXES = {
    "profile",
    "shop",
    "cart",
    "checkout",
    "orders",
    "wishlist",
    "b2b",
    "rfq",
    "org-employees",
    "b2b-clients",
    "dashboard",
    "franchise",
    "network",
    "agent-studio",
    "agent-history",
    "marketplaces",
    "employee",
    "platform",
    "knowledge",
    "components",
    "products",
    "product",
    "organization",
    "ops",
    "supplier-catalog",
    "portal",
    "payguard",
    "cross-reference",
    "profitguard",
    "ai-pipeline",
    "demo",
}

_BACKEND_ONLY_ROOT_HTML = """<!DOCTYPE html>
<html lang="ru">
<head><meta charset="utf-8"><title>Electronics Network API</title></head>
<body>
  <p>Бэкенд запущен без собранного SPA (<code>frontend/dist/</code> отсутствует).</p>
  <ul>
    <li><a href="/api/v1/">Корень API</a></li>
    <li><a href="/api/docs/">Swagger UI</a> (staff)</li>
    <li><a href="/api/redoc/">ReDoc</a> (staff)</li>
    <li><a href="/admin/">Админ-панель Django</a></li>
    <li><a href="/healthz/">healthz</a></li>
  </ul>
  <p>В разработке UI обычно открывают через Vite (например <code>docker compose up frontend-dev</code> → порт 5173).</p>
</body>
</html>
"""

_CHECK_HTML = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="icon" type="image/svg+xml" href="/favicon.svg">
  <title>Бэкенд Electronics Network</title>
  <style>
    :root { color-scheme: light; font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
    body { margin: 0; background: #f8fafc; color: #172033; }
    main { max-width: 760px; margin: 48px auto; padding: 0 24px; }
    h1 { margin: 0 0 8px; font-size: 32px; line-height: 1.15; }
    p { margin: 0 0 24px; color: #536175; }
    ul { display: grid; gap: 10px; padding: 0; margin: 0; list-style: none; }
    a { display: block; padding: 12px 14px; border: 1px solid #d8e0ea; border-radius: 8px; color: #1452cc; background: #fff; text-decoration: none; }
    a:hover { border-color: #9bb7e8; background: #f4f8ff; }
    a.inline-link { display: inline; padding: 0; border: 0; border-radius: 0; background: transparent; text-decoration: underline; }
    a.inline-link:hover { background: transparent; border-color: transparent; }
    code { padding: 2px 5px; border-radius: 5px; background: #e8edf5; }
  </style>
</head>
<body>
  <main>
    <h1>Бэкенд Electronics Network</h1>
    <p>Django запущен на <code>:8000</code>. __FRONTEND_HINT__</p>
    <ul>
      <li><a href="/api/v1/">Корень API</a></li>
      <li><a href="/api/docs/">Swagger UI</a></li>
      <li><a href="/api/redoc/">ReDoc</a></li>
      <li><a href="/admin/">Админ-панель Django</a></li>
      <li><a href="/healthz/">healthz</a></li>
      <li><a href="/readyz/">readyz</a></li>
      <li><a href="/worker-healthz/">worker-healthz</a></li>
    </ul>
  </main>
</body>
</html>
"""

_FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="#172033"/>
  <path d="M18 20h28v7H27v7h17v7H27v3h20v7H18z" fill="#ffffff"/>
  <circle cx="47" cy="20" r="5" fill="#3ddc97"/>
</svg>
"""


def check_view(request: HttpRequest) -> HttpResponse:
    """Вернуть удобную для браузера страницу проверки backend."""

    if app_settings.environment == "dev":
        frontend_hint = (
            'Локальный frontend (Vite): '
            '<a class="inline-link" href="http://localhost:5173/">http://localhost:5173/</a>.'
        )
    else:
        frontend_hint = "Собранный frontend обслуживается этим же backend."

    response = HttpResponse(
        _CHECK_HTML.replace("__FRONTEND_HINT__", frontend_hint),
        content_type="text/html; charset=utf-8",
    )
    response["Cache-Control"] = "no-store"
    return response


def favicon_svg(request: HttpRequest) -> HttpResponse:
    """Вернуть favicon проекта для служебных backend-страниц."""

    response = HttpResponse(_FAVICON_SVG, content_type="image/svg+xml")
    response["Cache-Control"] = "public, max-age=86400"
    return response


def spa_index(request: HttpRequest, path: str = "") -> HttpResponse:
    """Вернуть собранный React index.html для SPA-маршрутов."""

    index_path: Path = settings.FRONTEND_SPA_INDEX_HTML

    normalized = path.strip("/")
    if normalized:
        # Backend-like неизвестные URL не должны маскироваться SPA-страницей.
        if any(normalized == p.rstrip("/") or normalized.startswith(p) for p in _BACKEND_PREFIXES):
            raise Http404("Backend-маршрут не найден.")
        first_segment = normalized.split("/", 1)[0]
        if first_segment not in _FRONTEND_ROUTE_PREFIXES:
            raise Http404("Frontend-маршрут не найден.")

    if not index_path.exists():
        if path == "":
            return HttpResponse(
                _BACKEND_ONLY_ROOT_HTML,
                content_type="text/html; charset=utf-8",
            )
        raise Http404(
            "Frontend build не найден. В разработке откройте Vite-приложение; "
            "для production выполните 'npm run build' в каталоге frontend/."
        )

    return HttpResponse(
        index_path.read_text(encoding="utf-8"),
        content_type="text/html; charset=utf-8",
    )
