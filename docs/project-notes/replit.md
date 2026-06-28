# Replit и локальные заметки

> Историческая заметка по Replit/technical context. Актуальные правила запуска, портов и окружений находятся в `docs/technical/development.md`, а архитектурное решение по `DEBUG`/`ENVIRONMENT` — в `docs/adr/0001-debug-and-environment.md`.

## Актуальные порты

| Порт | Сервис |
|---|---|
| `8000` | Django backend / Gunicorn |
| `5173` | Vite frontend |

Порт `5000` больше не используется в актуальной схеме проекта.

## Запуск

Backend:

```bash
bash scripts/backend.sh
```

Локально на Windows backend + Celery:

```powershell
.\scripts\dev.ps1 -SkipFrontend
```

Если нужен autoreload Django при изменениях Python-файлов:

```powershell
.\scripts\dev.ps1 -SkipFrontend -DevWatch
```

Frontend:

```bash
cd frontend
npm run dev
```

Frontend открывается на `http://localhost:5173`, backend — на `http://localhost:8000`.
Если на Windows/Docker Desktop `localhost:5173` зависает, проверьте `http://127.0.0.1:5173`: это тот же Vite-порт, но с принудительным IPv4.

Backend на `:8000` также может показывать собранный frontend после `npm run build` и `collectstatic`. Это удобно как локальная production-like проверка без полного Docker.

## Окружения

- Локальная разработка: `DEBUG=True`, `ENVIRONMENT=dev`.
- Полный Docker: `DEBUG=False`, `ENVIRONMENT=preprod`.
- Production: `DEBUG=False`, `ENVIRONMENT=prod`.

`DEBUG` не является признаком dev/prod. Он включает только технический debug-режим Django.

## Полезные endpoints

- `/check/` — browser-friendly проверка backend, ссылки на API/docs/admin/health.
- `/api/v1/` — корень API.
- `/api/docs/` — Swagger UI.
- `/api/redoc/` — ReDoc.
- `/admin/` — Django admin.
- `/healthz/` — liveness.
- `/readyz/` — readiness.
- `/worker-healthz/` — диагностика broker Celery.

## Gotchas

- В production не включайте `DEBUG=True`; используйте `LOG_LEVEL=DEBUG`, Sentry и логи.
- В `ENVIRONMENT=prod` приложение откажется стартовать с небезопасными production-настройками, например `ALLOWED_HOSTS=*`.
- В `ENVIRONMENT=prod` SQLAlchemy broker для Celery запрещен; используйте Redis.
- `/check/` показывает ссылку на Vite только в `ENVIRONMENT=dev`.
