# Руководство по разработке

Этот документ описывает актуальные режимы запуска, порты, переменные окружения и диагностические endpoints. Архитектурное правило про `DEBUG` и `ENVIRONMENT` зафиксировано в [ADR 0001](../adr/0001-debug-and-environment.md).

## Режимы окружения

| Режим | DEBUG | ENVIRONMENT | Для чего |
|---|---|---|---|
| Локальная разработка | `True` | `dev` | Быстро писать код, запускать Vite, пользоваться dev-подсказками |
| Полный Docker | `False` | `preprod` | Проверять production-like сборку перед CI/deploy |
| Production | `False` | `prod` | Боевой запуск с fail-fast защитами |

`DEBUG` не является признаком dev/prod. Он включает технический debug-режим Django. Смысл окружения задает `ENVIRONMENT`.

В production не включайте `DEBUG=True` даже для временной диагностики. Используйте `LOG_LEVEL=DEBUG`, Sentry, логи и защищенные диагностические инструменты.

## Порты

| Порт | Сервис | Когда используется |
|---|---|---|
| `8000` | Django backend / Gunicorn | Локальный backend, Docker web, API, admin, health endpoints |
| `5173` | Vite frontend | Локальная разработка frontend |

Порт `5000` не используется для сервисов проекта.

## Локальная разработка без Docker

Backend запускается на `http://localhost:8000`.

```powershell
.\scripts\dev.ps1 -SkipFrontend
```

По умолчанию Django стартует без autoreload, а Celery работает отдельным стабильным процессом. Если нужно, чтобы Django перезапускался при изменении Python-файлов, используйте:

```powershell
.\scripts\dev.ps1 -SkipFrontend -DevWatch
```

Frontend запускается отдельно на `http://localhost:5173`.

```powershell
cd frontend
npm run dev
```

Vite проксирует backend-запросы на Django `:8000`.

### Dev/preprod-гибрид: собранный frontend через backend

Локальный backend на `:8000` может показывать не только `/check/`, но и собранный frontend. Это удобно для быстрой production-like проверки без полного Docker:

```powershell
docker compose up frontend-dev
docker compose exec frontend-dev npm run build
poetry run python manage.py collectstatic --noinput
```

После этого:

- `http://localhost:8000/check/` проверяет backend и ссылки на API/docs/admin/health;
- `http://localhost:8000/` показывает собранный frontend через Django;
- `http://localhost:5173/` остается Vite dev server с HMR.

Если backend запущен на Windows и держит файлы `staticfiles/`, `collectstatic --clear` может получить `PermissionError`. В таком случае используйте `collectstatic --noinput` без `--clear` или остановите backend перед полной очисткой staticfiles.

## Локальная разработка с frontend в Docker

Режим удобен на Windows, когда backend и Celery работают на хосте, а Vite запускается в Node-контейнере.

```powershell
.\scripts\dev.ps1 -SkipFrontend
docker compose up frontend-dev
```

Открывайте frontend по адресу:

```text
http://localhost:5173
```

На Windows/Docker Desktop `localhost` может сначала резолвиться в IPv6 `::1`. Если `http://localhost:5173/` зависает, а контейнер `frontend-dev` запущен, откройте принудительно IPv4-адрес:

```text
http://127.0.0.1:5173
```

Это не отдельный режим приложения, а обход сетевой неоднозначности `localhost` на хосте.

В этом режиме Vite внутри контейнера проксирует `/api`, `/auth`, `/admin`, `/healthz`, `/readyz`, `/worker-healthz` и `/static` на Django по адресу `http://host.docker.internal:8000`.

Для Docker Desktop на Windows включен polling (`CHOKIDAR_USEPOLLING`, `WATCHPACK_POLLING`, `server.watch.usePolling`). Обычно контейнер frontend не нужно пересобирать при правках `.tsx`, `.ts` и CSS. Перезапуск нужен при изменении `vite.config.ts`, `.env`, `docker-compose.yml` или зависимостей.

## Полный Docker

Полный Docker нужен для локального запуска без host Python/Node и для production-like проверки перед CI/deploy.

```powershell
copy .env.docker.example .env.docker
# Edit .env.docker:
# - set SECRET_KEY to any local secret
# - set DJANGO_SUPERUSER_PASSWORD to create admin user `admin`
# - keep OPENAI_API_KEY empty unless real AI calls are needed
docker compose up --build
```

Первый запуск собирает backend image, React frontend и staticfiles внутри Docker. В рабочем проверенном сценарии build context остается маленьким благодаря `.dockerignore`.

После старта:

- `http://localhost:8000/` показывает backend-served frontend;
- `http://localhost:8000/check/` проверяет backend и ссылки на API/docs/admin/health;
- `http://localhost:8000/admin/` открывает Django admin.

Админ создается entrypoint'ом только если в `.env.docker` задан `DJANGO_SUPERUSER_PASSWORD`. При пустом пароле пользователь не создается.

В этом режиме используется:

- `DEBUG=True`;
- `ENVIRONMENT=dev`;
- backend/Gunicorn на `http://localhost:8000`;
- Redis для Celery;
- PostgreSQL/pgvector из compose-сервиса `db`;
- собранный frontend, который обслуживается backend-ом после build.

Docker-only frontend dev с Vite:

```powershell
docker compose --profile dev up frontend-dev web db redis
```

Открывайте `http://localhost:5173/`. Vite проксирует API-запросы на `http://web:8000` внутри compose-сети.

Остановка:

```powershell
docker compose down
```

Полный сброс данных:

```powershell
docker compose down -v
docker compose up --build
```

## Переменные окружения

Шаблоны:

| Файл | Для чего | Базовые значения |
|---|---|---|
| `.env.example` | Локальная разработка без Docker | `DEBUG=True`, `ENVIRONMENT=dev` |
| `.env.docker.example` | Безопасный шаблон для полного Docker | `DEBUG=True`, `ENVIRONMENT=dev`, без реальных секретов |
| `.env.docker` | Локальный полный Docker на Windows | Git-ignored локальная копия `.env.docker.example` |
| `.env` на preprod/prod | Генерируется CI | `DEBUG=False`, `ENVIRONMENT=preprod` или `prod` |

Ключевые переменные:

| Переменная | Назначение |
|---|---|
| `SECRET_KEY` | Django secret key |
| `DATABASE_URL` | Единая строка подключения к PostgreSQL |
| `DEBUG` | Только технический debug-режим Django |
| `ENVIRONMENT` | Смысловое окружение: `dev`, `preprod`, `prod` |
| `ALLOWED_HOSTS` | Разрешенные host headers |
| `CSRF_TRUSTED_ORIGINS` | Доверенные origins для CSRF |
| `CORS_ALLOWED_ORIGINS` | Origins для frontend-запросов |
| `CELERY_BROKER_URL` | Broker Celery: memory/sqla в dev, Redis в Docker/prod |
| `AI_PROVIDER` | `openai`, `yandexgpt`, `gigachat`, `openai_compatible` |
| `SENTRY_DSN` | DSN для Sentry; пустой локально |

Все переменные читаются через `electronics_network/config.py`.

## Диагностические URLs

| URL | Назначение |
|---|---|
| `http://localhost:8000/check/` | Browser-friendly проверка backend с ссылками на API/docs/admin/health |
| `http://localhost:5173/` | Vite frontend в локальной разработке |
| `http://localhost:8000/api/v1/` | Корень API |
| `http://localhost:8000/api/docs/` | Swagger UI |
| `http://localhost:8000/api/redoc/` | ReDoc |
| `http://localhost:8000/admin/` | Django admin |
| `http://localhost:8000/healthz/` | Liveness: процесс Django отвечает |
| `http://localhost:8000/readyz/` | Readiness: Django готов обслуживать запросы, включая БД/миграции/Celery-check |
| `http://localhost:8000/worker-healthz/` | Проверка broker-настроек Celery |

`/check/` показывает ссылку на `http://localhost:5173/` только в `ENVIRONMENT=dev`. В `preprod` и `prod` локальная Vite-ссылка не выводится.

## Health endpoints

- `/healthz/` отвечает быстро и показывает, что процесс Django жив.
- `/readyz/` проверяет готовность обслуживать трафик: соединение с БД, миграции и доступность Celery worker, если broker настроен.
- `/worker-healthz/` помогает отдельно диагностировать broker Celery: Redis, SQLAlchemy, memory или неизвестный transport.

## Тесты

Полный локальный прогон:

```bash
bash scripts/run-tests.sh
```

Один chunk:

```bash
bash scripts/run-tests.sh --chunk 4
```

Точечная проверка health endpoints:

```bash
poetry run pytest network/tests/test_health_views.py -q
```

## Линтинг и типизация

```bash
poetry run ruff check .
poetry run ruff format --check .
poetry run mypy electronics_network network data_sync ai_assistant
```

Frontend:

```bash
cd frontend
npm run typecheck
npm test
npm run build
```

## Demo data

```bash
python manage.py load_demo_data
python manage.py load_demo_data --reset
python manage.py load_demo_data --reset --no-input
python manage.py load_demo_data --dry-run
```

Demo password для демо-пользователей: `demo-password-123`.
