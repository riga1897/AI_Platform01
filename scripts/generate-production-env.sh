#!/usr/bin/env bash
# =============================================================================
# Генератор .env для production-окружения (VPS / CI/CD)
#
# Использование:
#   bash scripts/generate-production-env.sh > /path/to/.env
#   chmod 600 /path/to/.env
#
# Требует переменных окружения CI/CD или ручного задания перед запуском:
#   PROD_SECRET_KEY, PROD_DB_URL, PROD_DOMAIN,
#   PROD_SUPERUSER_PASSWORD, PROD_EMAIL_HOST, ...
#
# Все чувствительные значения читаются из окружения, не хардкодятся.
# Скрипт идемпотентен: повторный запуск с теми же входными данными
# даёт тот же результат.
# =============================================================================

set -euo pipefail

: "${PROD_SECRET_KEY:?Необходимо задать PROD_SECRET_KEY}"
: "${PROD_DB_URL:?Необходимо задать PROD_DB_URL}"
: "${PROD_DOMAIN:?Необходимо задать PROD_DOMAIN (например: your-domain.ru)}"
: "${PROD_SUPERUSER_PASSWORD:?Необходимо задать PROD_SUPERUSER_PASSWORD}"
: "${PROD_EMAIL_HOST:?Необходимо задать PROD_EMAIL_HOST для production}"
: "${PROD_EMAIL_HOST_USER:?Необходимо задать PROD_EMAIL_HOST_USER для production}"
: "${PROD_EMAIL_HOST_PASSWORD:?Необходимо задать PROD_EMAIL_HOST_PASSWORD для production}"
: "${YANDEX_CLOUD_FOLDER_ID:?Необходимо задать YANDEX_CLOUD_FOLDER_ID для production}"
: "${YANDEX_CLOUD_API_KEY:?Необходимо задать YANDEX_CLOUD_API_KEY для production}"

cat <<EOF
# =============================================================================
# .env для production — сгенерировано скриптом scripts/generate-production-env.sh
# Не редактировать вручную; не коммитить; chmod 600
# =============================================================================

# --- Django: основные ---
DEBUG=False
SECRET_KEY=${PROD_SECRET_KEY}
ALLOWED_HOSTS=${PROD_DOMAIN},www.${PROD_DOMAIN}
CSRF_TRUSTED_ORIGINS=https://${PROD_DOMAIN},https://www.${PROD_DOMAIN}
ENVIRONMENT=prod

# --- База данных ---
DATABASE_URL=${PROD_DB_URL}

# --- Суперпользователь ---
DJANGO_SUPERUSER_USERNAME=${PROD_SUPERUSER_USERNAME:-admin}
DJANGO_SUPERUSER_EMAIL=${PROD_SUPERUSER_EMAIL:-admin@${PROD_DOMAIN}}
DJANGO_SUPERUSER_PASSWORD=${PROD_SUPERUSER_PASSWORD}

# --- Локализация ---
TIME_ZONE=Europe/Moscow
LANGUAGE_CODE=ru-ru

# --- AI-провайдер (152-ФЗ: только российские провайдеры в prod) ---
AI_PROVIDER=yandexgpt
YANDEX_CLOUD_FOLDER_ID=${YANDEX_CLOUD_FOLDER_ID}
YANDEX_CLOUD_API_KEY=${YANDEX_CLOUD_API_KEY}

# --- JWT (prod: короткие токены) ---
JWT_ACCESS_TOKEN_MINUTES=${JWT_ACCESS_TOKEN_MINUTES:-15}
JWT_REFRESH_TOKEN_DAYS=${JWT_REFRESH_TOKEN_DAYS:-1}

# --- Лимит активных сессий ---
MAX_ACTIVE_SESSIONS=${MAX_ACTIVE_SESSIONS:-3}

# --- Email-верификация (в prod всегда mandatory через config.py validator) ---
ACCOUNT_EMAIL_VERIFICATION=mandatory

# --- Email / SMTP ---
EMAIL_HOST=${PROD_EMAIL_HOST}
EMAIL_PORT=${PROD_EMAIL_PORT:-587}
EMAIL_USE_TLS=${PROD_EMAIL_USE_TLS:-True}
EMAIL_USE_SSL=False
EMAIL_HOST_USER=${PROD_EMAIL_HOST_USER}
EMAIL_HOST_PASSWORD=${PROD_EMAIL_HOST_PASSWORD}
DEFAULT_FROM_EMAIL=${PROD_DEFAULT_FROM_EMAIL:-noreply@${PROD_DOMAIN}}
EMAIL_SUBJECT_PREFIX=[Retail Network]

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
