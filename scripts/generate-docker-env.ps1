# =============================================================================
# Генератор .env для Windows + Docker окружения (ENVIRONMENT=preprod)
#
# Использование (PowerShell):
#   $env:YANDEX_CLOUD_FOLDER_ID="<id>"; $env:YANDEX_CLOUD_API_KEY="<key>"
#   .\scripts\generate-docker-env.ps1 | Out-File -Encoding utf8 .env
#
# Требует переменных окружения:
#   YANDEX_CLOUD_FOLDER_ID, YANDEX_CLOUD_API_KEY
#
# Опциональные (с дефолтами):
#   DOCKER_DB_URL             — дефолт: postgresql://ai_platform_user:ai_platform_password@db:5432/ai_platform_db
#   DOCKER_SUPERUSER_PASSWORD — дефолт: пусто (суперпользователь не создаётся автоматически)
#   DOCKER_SUPERUSER_USERNAME — дефолт: admin
#   DOCKER_SUPERUSER_EMAIL    — дефолт: admin@example.com
#
# SECRET_KEY генерируется автоматически через .NET RNGCryptoServiceProvider
# (каждый запуск — новый ключ; openssl не требуется).
# .env.docker — шаблон-документация; этот скрипт — рекомендованный способ настройки.
# =============================================================================

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# --- Fail-fast: обязательные переменные ---
$FolderId = $env:YANDEX_CLOUD_FOLDER_ID
$ApiKey   = $env:YANDEX_CLOUD_API_KEY

if (-not $FolderId) {
    Write-Error "Необходимо задать YANDEX_CLOUD_FOLDER_ID"
    exit 1
}
if (-not $ApiKey) {
    Write-Error "Необходимо задать YANDEX_CLOUD_API_KEY"
    exit 1
}

# --- Генерация SECRET_KEY через .NET crypto (аналог openssl rand -base64 50) ---
$rng   = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 50
$rng.GetBytes($bytes)
$SecretKey = [System.Convert]::ToBase64String($bytes)

# --- Опциональные переменные с дефолтами ---
$DatabaseUrl       = if ($env:DOCKER_DB_URL)             { $env:DOCKER_DB_URL }             else { "postgresql://ai_platform_user:ai_platform_password@db:5432/ai_platform_db" }
$SuperuserPassword = if ($env:DOCKER_SUPERUSER_PASSWORD) { $env:DOCKER_SUPERUSER_PASSWORD } else { "" }
$SuperuserUsername = if ($env:DOCKER_SUPERUSER_USERNAME) { $env:DOCKER_SUPERUSER_USERNAME } else { "admin" }
$SuperuserEmail    = if ($env:DOCKER_SUPERUSER_EMAIL)    { $env:DOCKER_SUPERUSER_EMAIL }    else { "admin@example.com" }

# --- Вывод .env ---
@"
# =============================================================================
# .env для Windows + Docker (ENVIRONMENT=preprod)
# Сгенерировано скриптом scripts/generate-docker-env.ps1
# Не редактировать вручную; не коммитить
# =============================================================================

# --- Django: основные ---
DEBUG=False
SECRET_KEY=$SecretKey
ALLOWED_HOSTS=localhost,127.0.0.1
ENVIRONMENT=preprod

# --- База данных ---
# Используйте DATABASE_URL или детальные DB_* поля (альтернатива)
DATABASE_URL=$DatabaseUrl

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
DJANGO_SUPERUSER_USERNAME=$SuperuserUsername
DJANGO_SUPERUSER_EMAIL=$SuperuserEmail
DJANGO_SUPERUSER_PASSWORD=$SuperuserPassword

# --- Локализация ---
TIME_ZONE=Europe/Moscow
LANGUAGE_CODE=ru-ru

# --- AI-провайдер ---
AI_PROVIDER=yandexgpt
YANDEX_CLOUD_FOLDER_ID=$FolderId
YANDEX_CLOUD_API_KEY=$ApiKey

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
"@
