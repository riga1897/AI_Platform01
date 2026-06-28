#!/usr/bin/env bash
# =============================================================================
# Генератор .env для preprod-окружения (VPS / CI/CD)
#
# Использование:
#   bash scripts/generate-preprod-env.sh > /path/to/.env
#   chmod 600 /path/to/.env
#
# Требует переменных окружения CI/CD или ручного задания перед запуском:
#   PREPROD_SECRET_KEY, PREPROD_DB_URL, PREPROD_DOMAIN,
#   PREPROD_SUPERUSER_PASSWORD, PREPROD_EMAIL_HOST, ...
#
# Все чувствительные значения читаются из окружения, не хардкодятся.
# =============================================================================

set -euo pipefail

: "${PREPROD_SECRET_KEY:?Необходимо задать PREPROD_SECRET_KEY}"
: "${PREPROD_DB_URL:?Необходимо задать PREPROD_DB_URL}"
: "${PREPROD_DOMAIN:?Необходимо задать PREPROD_DOMAIN (например: preprod.your-domain.ru)}"
: "${PREPROD_SUPERUSER_PASSWORD:?Необходимо задать PREPROD_SUPERUSER_PASSWORD}"

cat <<EOF
# =============================================================================
# .env для preprod — сгенерировано скриптом scripts/generate-preprod-env.sh
# Не редактировать вручную; не коммитить; chmod 600
# =============================================================================

# --- Django: основные ---
DEBUG=False
SECRET_KEY=${PREPROD_SECRET_KEY}
ALLOWED_HOSTS=${PREPROD_DOMAIN}
CSRF_TRUSTED_ORIGINS=https://${PREPROD_DOMAIN}
ENVIRONMENT=preprod

# --- База данных ---
DATABASE_URL=${PREPROD_DB_URL}

# --- Суперпользователь ---
DJANGO_SUPERUSER_USERNAME=${PREPROD_SUPERUSER_USERNAME:-admin}
DJANGO_SUPERUSER_EMAIL=${PREPROD_SUPERUSER_EMAIL:-admin@${PREPROD_DOMAIN}}
DJANGO_SUPERUSER_PASSWORD=${PREPROD_SUPERUSER_PASSWORD}

# --- Локализация ---
TIME_ZONE=Europe/Moscow
LANGUAGE_CODE=ru-ru

# --- AI-провайдер ---
AI_PROVIDER=yandexgpt
YANDEX_CLOUD_FOLDER_ID=${YANDEX_CLOUD_FOLDER_ID:-}
YANDEX_CLOUD_API_KEY=${YANDEX_CLOUD_API_KEY:-}

# --- JWT ---
JWT_ACCESS_TOKEN_MINUTES=${JWT_ACCESS_TOKEN_MINUTES:-15}
JWT_REFRESH_TOKEN_DAYS=${JWT_REFRESH_TOKEN_DAYS:-1}

# --- Лимит активных сессий ---
MAX_ACTIVE_SESSIONS=${MAX_ACTIVE_SESSIONS:-3}

# --- Email-верификация ---
ACCOUNT_EMAIL_VERIFICATION=optional

# --- Email / SMTP ---
EMAIL_HOST=${PREPROD_EMAIL_HOST:-}
EMAIL_PORT=${PREPROD_EMAIL_PORT:-587}
EMAIL_USE_TLS=${PREPROD_EMAIL_USE_TLS:-True}
EMAIL_USE_SSL=False
EMAIL_HOST_USER=${PREPROD_EMAIL_HOST_USER:-}
EMAIL_HOST_PASSWORD=${PREPROD_EMAIL_HOST_PASSWORD:-}
DEFAULT_FROM_EMAIL=${PREPROD_DEFAULT_FROM_EMAIL:-noreply@${PREPROD_DOMAIN}}
EMAIL_SUBJECT_PREFIX=[Retail Network preprod]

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
