#!/usr/bin/env bash
# =============================================================================
# Генератор .env для Windows + Docker окружения (ENVIRONMENT=preprod)
#
# Использование:
#   bash scripts/generate-docker-env.sh > .env
#   chmod 600 .env
#
# Требует переменных окружения:
#   YANDEX_CLOUD_FOLDER_ID, YANDEX_CLOUD_API_KEY
#
# Опциональные (с дефолтами):
#   DOCKER_DB_URL          — дефолт: postgresql://ai_platform_user:ai_platform_password@db:5432/ai_platform_db
#   DOCKER_SUPERUSER_PASSWORD — дефолт: пусто (суперпользователь не создаётся автоматически)
#
# SECRET_KEY генерируется автоматически через openssl (каждый запуск — новый ключ).
# .env.docker — шаблон-документация; этот скрипт — рекомендованный способ настройки.
# =============================================================================

set -euo pipefail

: "${YANDEX_CLOUD_FOLDER_ID:?Необходимо задать YANDEX_CLOUD_FOLDER_ID}"
: "${YANDEX_CLOUD_API_KEY:?Необходимо задать YANDEX_CLOUD_API_KEY}"

SECRET_KEY="$(openssl rand -base64 50 | tr -d '\n')"
DATABASE_URL="${DOCKER_DB_URL:-postgresql://ai_platform_user:ai_platform_password@db:5432/ai_platform_db}"
SUPERUSER_PASSWORD="${DOCKER_SUPERUSER_PASSWORD:-}"

cat <<EOF
# =============================================================================
# .env для Windows + Docker (ENVIRONMENT=preprod)
# Сгенерировано скриптом scripts/generate-docker-env.sh
# Не редактировать вручную; не коммитить; chmod 600
# =============================================================================

# --- Django: основные ---
DEBUG=False
SECRET_KEY=${SECRET_KEY}
ALLOWED_HOSTS=localhost,127.0.0.1
ENVIRONMENT=preprod

# --- База данных ---
# Используйте DATABASE_URL или детальные DB_* поля (альтернатива)
DATABASE_URL=${DATABASE_URL}

# --- Celery broker ---
# В Docker используется Redis (сервис redis из compose).
# В Replit dev-окружении используется django-db:// (без Redis).
CELERY_BROKER_URL=redis://redis:6379/0

# Детальный формат (альтернатива DATABASE_URL; игнорируется если задан DATABASE_URL):
# DB_ENGINE=django.db.backends.postgresql
# DB_NAME=ai_platform_db
# DB_USER=ai_platform_user
# DB_PASSWORD=ai_platform_password
# DB_HOST=db
# DB_PORT=5432
DB_ENGINE=
DB_NAME=
DB_USER=
DB_PASSWORD=
DB_HOST=
DB_PORT=

# --- Суперпользователь (создаётся идемпотентно при старте) ---
DJANGO_SUPERUSER_USERNAME=${DOCKER_SUPERUSER_USERNAME:-admin}
DJANGO_SUPERUSER_EMAIL=${DOCKER_SUPERUSER_EMAIL:-admin@example.com}
DJANGO_SUPERUSER_PASSWORD=${SUPERUSER_PASSWORD}

# --- Локализация ---
TIME_ZONE=Europe/Moscow
LANGUAGE_CODE=ru-ru

# --- AI-провайдер ---
AI_PROVIDER=yandexgpt
YANDEX_CLOUD_FOLDER_ID=${YANDEX_CLOUD_FOLDER_ID}
YANDEX_CLOUD_API_KEY=${YANDEX_CLOUD_API_KEY}

# --- CSRF ---
CSRF_TRUSTED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

# --- CSRF / Session cookies ---
# Docker-окружение работает по http, поэтому Secure=False и SameSite=Lax
CSRF_COOKIE_SAMESITE=Lax
CSRF_COOKIE_SECURE=False
SESSION_COOKIE_SAMESITE=Lax
SESSION_COOKIE_SECURE=False

# --- Security headers (отключены для локального Docker) ---
SECURE_SSL_REDIRECT=False
SECURE_HSTS_SECONDS=0
SECURE_HSTS_INCLUDE_SUBDOMAINS=False
SECURE_HSTS_PRELOAD=False

# --- CORS ---
CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

# --- JWT ---
JWT_ACCESS_TOKEN_MINUTES=15
JWT_REFRESH_TOKEN_DAYS=1

# --- Лимит активных сессий ---
MAX_ACTIVE_SESSIONS=3

# --- Email-верификация ---
ACCOUNT_EMAIL_VERIFICATION=optional

# --- Email / SMTP (пусто → console backend) ---
EMAIL_HOST=
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
DEFAULT_FROM_EMAIL=noreply@your-domain.ru
EMAIL_SUBJECT_PREFIX=[Retail Network Docker]

# --- Статика и медиа ---
STATIC_URL=static/
STATIC_ROOT=staticfiles
STATICFILES_STORAGE=whitenoise.storage.CompressedManifestStaticFilesStorage
MEDIA_URL=media/
MEDIA_ROOT=media

# --- Django internals ---
DEFAULT_AUTO_FIELD=django.db.models.BigAutoField
USE_I18N=True
USE_TZ=True
EOF
