"""
Настройки Django для проекта electronics_network.

Источники значений
------------------
1. Управляющие параметры (меняются между окружениями):
   читаются из electronics_network/config.py → AppSettings → переменные окружения / .env.
   Все такие присваивания сопровождены комментарием «# from env».

2. Архитектурные константы (не зависят от окружения):
   INSTALLED_APPS, MIDDLEWARE, TEMPLATES, AUTH_PASSWORD_VALIDATORS и т.п.
   Это проектные решения — их не нужно трогать через env.
   Такие блоки помечены «# constant».

Чувствительные данные — только в переменных окружения / Replit Secrets.
Поддерживает Replit, Windows (локально), Docker.
"""

import os
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

from electronics_network.config import app_settings
from electronics_network.sentry import init_sentry

BASE_DIR: Path = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Управляющие параметры — from env
# ---------------------------------------------------------------------------
SECRET_KEY: str = app_settings.secret_key  # env: SECRET_KEY
DEBUG: bool = app_settings.debug  # env: DEBUG
ALLOWED_HOSTS: list[str] = [h.strip() for h in app_settings.allowed_hosts.split(",") if h.strip()]  # env: ALLOWED_HOSTS
# Базовый список из .env (localhost для локальной разработки, домен для prod/preprod)
CSRF_TRUSTED_ORIGINS: list[str] = [h.strip() for h in app_settings.csrf_trusted_origins.split(",") if h.strip()]
# Динамически добавляем Replit-домены из env (REPLIT_DEV_DOMAIN, REPLIT_DOMAINS)
_replit_dev_domain: str = os.environ.get("REPLIT_DEV_DOMAIN", "")
if _replit_dev_domain:
    _replit_origin = f"https://{_replit_dev_domain}"
    if _replit_origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(_replit_origin)

_replit_domains_raw: str = os.environ.get("REPLIT_DOMAINS", "")
for _rd in _replit_domains_raw.split(",") if _replit_domains_raw else []:
    _rd = _rd.strip()
    _rd_origin = f"https://{_rd}"
    if _rd and _rd_origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(_rd_origin)  # pragma: no cover

# SITE_URL — абсолютный базовый URL сайта для генерации ссылок в письмах.
# Приоритет: env SITE_URL → REPLIT_DEV_DOMAIN → пусто (ссылка будет относительной).
SITE_URL: str = (
    os.environ.get("SITE_URL", "").rstrip("/") or (_replit_dev_domain and f"https://{_replit_dev_domain}") or ""
)

# Wildcard для всего Replit-кластера (покрывает *.pike.repl.co и *.pike.replit.dev)
_replit_cluster: str = os.environ.get("REPLIT_CLUSTER", "")
if _replit_cluster:
    CSRF_TRUSTED_ORIGINS += [
        f"https://*.{_replit_cluster}.repl.co",
        f"https://*.{_replit_cluster}.replit.dev",
    ]

LANGUAGE_CODE: str = app_settings.language_code  # env: LANGUAGE_CODE
TIME_ZONE: str = app_settings.time_zone  # env: TIME_ZONE

MAX_ACTIVE_SESSIONS: int = app_settings.max_active_sessions  # env: MAX_ACTIVE_SESSIONS

# Флаги витрины / SaaS (из env; для будущего API и серверной логики)
ENABLE_PLATFORM_ADMIN: bool = app_settings.enable_platform_admin
ENABLE_SAAS_MODULES: bool = app_settings.enable_saas_modules
ENABLE_DEMO_MODE: bool = app_settings.enable_demo_mode
ENABLE_PAYMENTS: bool = app_settings.enable_payments
ENABLE_SBP: bool = app_settings.enable_sbp
ENABLE_YOOKASSA: bool = app_settings.enable_yookassa
ENABLE_TBANK: bool = app_settings.enable_tbank
ENABLE_CLOUDPAYMENTS: bool = app_settings.enable_cloudpayments
DEFAULT_COUNTRY: str = app_settings.default_country
DEFAULT_CURRENCY: str = app_settings.default_currency
DEFAULT_LANGUAGE: str = app_settings.default_language

# ---------------------------------------------------------------------------
# Архитектурные константы — constant
# ---------------------------------------------------------------------------
INSTALLED_APPS: list[str] = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    # Third-party
    "corsheaders",
    "rest_framework",
    "django_filters",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.yandex",
    "allauth.socialaccount.providers.vk",
    "dj_rest_auth",
    "dj_rest_auth.registration",
    "rest_framework_simplejwt.token_blacklist",
    "django_otp",
    "django_otp.plugins.otp_totp",
    # OpenAPI schema
    "drf_spectacular",
    # Celery result backend
    "django_celery_results",
    # Celery beat periodic task scheduler
    "django_celery_beat",
    # Project apps
    "network",
    "data_sync",
    "ai_assistant",
    "marketplace_hub",
    "payments",
]

SITE_ID: int = 1

AUTHENTICATION_BACKENDS: list[str] = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

MIDDLEWARE: list[str] = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF: str = "electronics_network.urls"

TEMPLATES: list[dict[str, Any]] = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION: str = "electronics_network.wsgi.application"

AUTH_PASSWORD_VALIDATORS: list[dict[str, str]] = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

USE_I18N: bool = app_settings.use_i18n  # env: USE_I18N
USE_TZ: bool = app_settings.use_tz  # env: USE_TZ

STATIC_URL: str = app_settings.static_url
STATIC_ROOT: Path = BASE_DIR / app_settings.static_root
STATICFILES_STORAGE: str = app_settings.staticfiles_storage

# Include the built React frontend assets so WhiteNoise/collectstatic picks them up.
# Only added when the build output exists — this is a no-op in a fresh checkout
# or CI before `npm run build` is executed.
_frontend_dist: Path = BASE_DIR / "frontend" / "dist"
if _frontend_dist.exists():
    STATICFILES_DIRS: list[Path] = [_frontend_dist]

# SPA index.html (сборка `npm run build` в frontend/). При нескольких UI в monorepo
# путь можно будет переопределить через env/настройки; по умолчанию — основной bundle.
FRONTEND_SPA_INDEX_HTML: Path = BASE_DIR / "frontend" / "dist" / "index.html"

MEDIA_URL: str = app_settings.media_url
MEDIA_ROOT: Path = BASE_DIR / app_settings.media_root

DEFAULT_AUTO_FIELD: str = app_settings.default_auto_field

# ---------------------------------------------------------------------------
# База данных — from env
# DATABASE_URL (приоритет) или DB_* переменные.
# ---------------------------------------------------------------------------
if app_settings.database_url:
    import dj_database_url

    DATABASES: dict[str, Any] = {
        "default": dj_database_url.parse(app_settings.database_url),
    }
else:  # pragma: no cover
    DATABASES = {
        "default": {
            "ENGINE": app_settings.db_engine,  # env: DB_ENGINE
            "NAME": app_settings.db_name,  # env: DB_NAME
            "USER": app_settings.db_user,  # env: DB_USER
            "PASSWORD": app_settings.db_password,  # env: DB_PASSWORD
            "HOST": app_settings.db_host,  # env: DB_HOST
            "PORT": app_settings.db_port,  # env: DB_PORT
        }
    }

# Pytest: опционально отдельный DSN (TEST_DATABASE_URL) с правами на
# CREATE EXTENSION vector, если основной DATABASE_URL / DB_* — не суперпользователь.
def _django_loaded_under_pytest() -> bool:
    return "pytest" in sys.modules or "pytest_django" in sys.modules


if app_settings.test_database_url and _django_loaded_under_pytest():
    import dj_database_url

    DATABASES = {"default": dj_database_url.parse(app_settings.test_database_url)}

# ---------------------------------------------------------------------------
# Email — from env
# EMAIL_PROVIDER задаёт бэкенд:
#   "smtp"      — прямой SMTP; если EMAIL_HOST пуст → console (dev).
#   "sendgrid"  — django-anymail SendGrid backend (SENDGRID_API_KEY обязателен).
#   "mailgun"   — django-anymail Mailgun backend (MAILGUN_API_KEY + MAILGUN_DOMAIN).
# ---------------------------------------------------------------------------
_email_provider: str = app_settings.email_provider  # env: EMAIL_PROVIDER

if _email_provider == "sendgrid":
    EMAIL_BACKEND: str = "anymail.backends.sendgrid.EmailBackend"
    ANYMAIL: dict = {
        "SENDGRID_API_KEY": app_settings.sendgrid_api_key,  # env: SENDGRID_API_KEY
    }
elif _email_provider == "mailgun":
    EMAIL_BACKEND = "anymail.backends.mailgun.EmailBackend"
    ANYMAIL = {
        "MAILGUN_API_KEY": app_settings.mailgun_api_key,  # env: MAILGUN_API_KEY
        "MAILGUN_SENDER_DOMAIN": app_settings.mailgun_domain,  # env: MAILGUN_DOMAIN
    }
else:
    # smtp (default)
    if app_settings.email_host:
        EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
        EMAIL_HOST: str = app_settings.email_host  # env: EMAIL_HOST
        EMAIL_PORT: int = app_settings.email_port  # env: EMAIL_PORT
        EMAIL_USE_TLS: bool = app_settings.email_use_tls  # env: EMAIL_USE_TLS
        EMAIL_USE_SSL: bool = app_settings.email_use_ssl  # env: EMAIL_USE_SSL
        EMAIL_HOST_USER: str = app_settings.email_host_user  # env: EMAIL_HOST_USER
        EMAIL_HOST_PASSWORD: str = app_settings.email_host_password  # env: EMAIL_HOST_PASSWORD
    else:
        EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

DEFAULT_FROM_EMAIL: str = app_settings.default_from_email  # env: DEFAULT_FROM_EMAIL
EMAIL_SUBJECT_PREFIX: str = app_settings.email_subject_prefix  # env: EMAIL_SUBJECT_PREFIX

# ---------------------------------------------------------------------------
# django-allauth — constant (email-only регистрация — архитектурное решение)
# ---------------------------------------------------------------------------
ACCOUNT_LOGIN_METHODS: set[str] = {"email"}
ACCOUNT_SIGNUP_FIELDS: list[str] = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION: str = app_settings.account_email_verification  # env: ACCOUNT_EMAIL_VERIFICATION

# ---------------------------------------------------------------------------
# djangorestframework-simplejwt — from env (таймауты) + constant (флаги)
# ---------------------------------------------------------------------------
SIMPLE_JWT: dict[str, Any] = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=app_settings.jwt_access_token_minutes),  # env: JWT_ACCESS_TOKEN_MINUTES
    "REFRESH_TOKEN_LIFETIME": timedelta(days=app_settings.jwt_refresh_token_days),  # env: JWT_REFRESH_TOKEN_DAYS
    "ROTATE_REFRESH_TOKENS": True,  # constant: всегда ротируем
    "BLACKLIST_AFTER_ROTATION": True,  # constant: всегда блэклистим старый
    "AUTH_HEADER_TYPES": ("Bearer",),  # constant: стандарт
    "AUTH_HEADER_NAME": "HTTP_AUTHORIZATION",  # constant
}

# ---------------------------------------------------------------------------
# dj-rest-auth — constant (API-first JWT, email-only регистрация)
# ---------------------------------------------------------------------------
REST_AUTH: dict[str, Any] = {
    "USE_JWT": True,
    "JWT_AUTH_RETURN_EXPIRATION": True,
    "JWT_AUTH_HTTPONLY": False,  # refresh токен в JSON-теле (API-first)
    "TOKEN_MODEL": None,  # DRF Token отключён полностью
    "REGISTER_SERIALIZER": "network.auth_serializers.EmailOnlyRegisterSerializer",
    "USER_DETAILS_SERIALIZER": "network.auth_serializers.UserWithProfileDetailsSerializer",
}

# ---------------------------------------------------------------------------
# Django REST Framework — constant (архитектурные дефолты)
# ---------------------------------------------------------------------------
REST_FRAMEWORK: dict[str, Any] = {
    "DEFAULT_PERMISSION_CLASSES": [
        "network.permissions.IsActiveEmployee",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_THROTTLE_CLASSES": [  # from env (rates)
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": app_settings.throttle_anon,  # env: THROTTLE_ANON
        "user": app_settings.throttle_user,  # env: THROTTLE_USER
        # "login" scope: applied by LoginRateThrottle to /auth/login/ and /auth/password/reset/
        "login": app_settings.throttle_login,  # env: THROTTLE_LOGIN
        # "2fa" scope: applied by TwoFARateThrottle to /auth/2fa/verify/ and /auth/2fa/disable/
        "2fa": app_settings.throttle_2fa,  # env: THROTTLE_2FA
        # "registration" scope: applied by RegistrationRateThrottle to /auth/registration/
        "registration": app_settings.throttle_registration,  # env: THROTTLE_REGISTRATION
        "ai": app_settings.throttle_ai,  # env: THROTTLE_AI
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",  # constant: OpenAPI
    "EXCEPTION_HANDLER": "network.auth_throttles.throttled_exception_handler",  # constant: retry_after_seconds in 429 body
}

# ---------------------------------------------------------------------------
# drf-spectacular — OpenAPI schema generation — constant
# ---------------------------------------------------------------------------

# Optional HTTP Basic Auth credentials for /api/docs/, /api/redoc/, /api/schema/.
# If both are set, docs_auth.py accepts these credentials in addition to admin-session/JWT.
# Leave empty (default) to disable Basic Auth and rely solely on admin-user gating.
SPECTACULAR_DOCS_USERNAME: str = app_settings.spectacular_docs_username  # env: SPECTACULAR_DOCS_USERNAME
SPECTACULAR_DOCS_PASSWORD: str = app_settings.spectacular_docs_password  # env: SPECTACULAR_DOCS_PASSWORD

SPECTACULAR_SETTINGS: dict[str, Any] = {
    "TITLE": "API платформы управления розничной сетью",
    "DESCRIPTION": "AI-платформа для управления розничной сетью",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "OrderStatusEnum": "network.models.Order.Status",
        "ReturnRequestStatusEnum": "network.models.ReturnRequest.Status",
        "WishlistItemStatusEnum": "network.models.WishlistItem.Status",
        "RFQStatusEnum": "network.models.RFQ.Status",
        "AgentPipelineStatusEnum": "ai_assistant.models.AgentPipeline.Status",
        "AgentStepStatusEnum": "ai_assistant.models.AgentStep.Status",
        "KnowledgeDocumentStatusEnum": "ai_assistant.models.KnowledgeDocument.Status",
        "MarketplaceSyncStatusEnum": "marketplace_hub.models.MarketplaceSyncLog.STATUS_CHOICES",
        "DataSyncJobStatusEnum": "data_sync.models.ImportJob.Status",
        "RagScopeEnum": "ai_assistant.models.SCOPE_CHOICES",
    },
}

# ---------------------------------------------------------------------------
# Celery — фоновые задачи — from env
# CELERY_BROKER_URL: по умолчанию "memory://" (dev/Replit, без Redis).
# В production задать явно: CELERY_BROKER_URL=redis://redis:6379/0.
# ---------------------------------------------------------------------------
CELERY_BROKER_URL: str = app_settings.celery_broker_url  # env: CELERY_BROKER_URL
CELERY_RESULT_BACKEND: str = "django-db"
CELERY_CACHE_BACKEND: str = "django-cache"
CELERY_RESULT_EXTENDED: bool = True
CELERY_TASK_TRACK_STARTED: bool = True
CELERY_TASK_SERIALIZER: str = "json"
CELERY_RESULT_SERIALIZER: str = "json"
CELERY_ACCEPT_CONTENT: list[str] = ["json"]
CELERY_TIMEZONE: str = app_settings.time_zone
CELERY_BROKER_TRANSPORT_OPTIONS: dict = (
    {"visibility_timeout": 3600} if app_settings.celery_broker_url.startswith("redis://") else {}
)

# ---------------------------------------------------------------------------
# Celery Beat — планировщик периодических задач — constant
# DATABASE_SCHEDULER хранит расписание в БД (таблицы django_celery_beat_*).
# Расписание выдерживает перезапуски сервиса и редактируется через /admin/.
# ---------------------------------------------------------------------------
CELERY_BEAT_SCHEDULER: str = "django_celery_beat.schedulers:DatabaseScheduler"

# Встроенное расписание (bootstrap).
# ВАЖНО: django-celery-beat обновляет записи БД из этого словаря при каждом
# старте beat-процесса. Это означает, что ручные правки через /admin/ →
# Periodic tasks будут перезаписаны при следующем перезапуске сервиса.
# Для постоянно изменяемых расписаний создавайте их через /admin/ с именами,
# отсутствующими в этом словаре, — тогда beat не тронет их.
CELERY_BEAT_SCHEDULE: dict = {
    # Мониторинг цен Wildberries — каждый час (интервал 3600 с).
    # WB поддерживает публичный поиск (supports_public_search=True),
    # токен не обязателен.
    "price-check-wb-hourly": {
        "task": "marketplace_hub.tasks.check_marketplace_prices_task",
        "schedule": 3600,  # секунды; интервал, не wall-clock cron
        "kwargs": {"marketplace_id": "wb", "query": "смартфон", "limit": 20},
        "options": {"expires": 3300},  # задача устаревает до следующего цикла
    },
    # Мониторинг цен Мегамаркет — каждый час (интервал 3600 с).
    # Мегамаркет также поддерживает публичный поиск.
    "price-check-megamarket-hourly": {
        "task": "marketplace_hub.tasks.check_marketplace_prices_task",
        "schedule": 3600,  # секунды; интервал, не wall-clock cron
        "kwargs": {"marketplace_id": "megamarket", "query": "смартфон", "limit": 20},
        "options": {"expires": 3300},
    },
    # Очистка устаревших JWT-токенов — раз в сутки (интервал 86400 с).
    # Первый запуск — через 24 ч после старта beat-процесса.
    # Для запуска в конкретное время суток замените на CrontabSchedule через /admin/.
    "flush-expired-tokens-daily": {
        "task": "network.tasks.flush_expired_tokens_task",
        "schedule": 86400,  # секунды; интервал, не wall-clock cron
        "options": {"expires": 82800},
    },
    # Мониторинг целевых цен вишлиста — каждые 4 часа.
    # Проверяет позиции с target_price и отправляет email когда цена достигнута.
    # Cooldown 7 дней между повторными уведомлениями об одной позиции.
    "check-wishlist-prices-every-4h": {
        "task": "network.tasks.check_wishlist_prices_task",
        "schedule": 14400,  # 4 часа в секундах
        "options": {"expires": 14000},
    },
    # Очистка зависших pipeline'ов — каждые 10 минут.
    # Если Celery-воркер упал посреди выполнения, pipeline навсегда остаётся
    # в статусе RUNNING.  Эта задача обнаруживает такие pipeline'ы
    # (updated_at старше 30 минут) и помечает их FAILED с понятным сообщением.
    "cleanup-stale-pipelines-every-10m": {
        "task": "ai_assistant.tasks.cleanup_stale_pipelines",
        "schedule": 600,  # 10 минут в секундах
        "options": {"expires": 540},
    },
    # Мониторинг дефицита склада — каждые 6 часов.
    # Находит позиции с quantity <= min_stock_level и уведомляет ADMIN/EMPLOYEE.
    "check-inventory-deficit-every-6h": {
        "task": "network.tasks.check_inventory_deficit_task",
        "schedule": 21600,  # 6 часов в секундах
        "options": {"expires": 21000},
    },
}

# ---------------------------------------------------------------------------
# Sentry — error tracking (опционально) — from env
# Без SENTRY_DSN init возвращает False и ничего не делает (dev-friendly).
# ---------------------------------------------------------------------------
init_sentry(
    dsn=app_settings.sentry_dsn,
    environment=app_settings.sentry_environment or app_settings.environment,
    traces_sample_rate=app_settings.sentry_traces_sample_rate,
    release=app_settings.sentry_release,
)

# ---------------------------------------------------------------------------
# CSRF / Session cookies — from env
# Replit / prod (HTTPS): "None" + True — обязательно для iframe и cross-site.
# Локальная разработка (http): CSRF_COOKIE_SAMESITE=Lax, CSRF_COOKIE_SECURE=False
# ---------------------------------------------------------------------------
CSRF_COOKIE_SAMESITE: str = app_settings.csrf_cookie_samesite  # env: CSRF_COOKIE_SAMESITE
CSRF_COOKIE_SECURE: bool = app_settings.csrf_cookie_secure  # env: CSRF_COOKIE_SECURE
SESSION_COOKIE_SAMESITE: str = app_settings.session_cookie_samesite  # env: SESSION_COOKIE_SAMESITE
SESSION_COOKIE_SECURE: bool = app_settings.session_cookie_secure  # env: SESSION_COOKIE_SECURE

# Replit (и большинство reverse-proxy) передаёт оригинальный протокол
# через X-Forwarded-Proto. Без этой настройки Django считает запросы http-,
# что ломает CSRF-проверку (secure cookie + http origin = 403).
SECURE_PROXY_SSL_HEADER: tuple[str, str] = ("HTTP_X_FORWARDED_PROTO", "https")

# ---------------------------------------------------------------------------
# Security headers — from env (выключены по умолчанию для dev/Replit)
# Включать только на VPS с TLS-терминацией на уровне nginx/caddy.
# ---------------------------------------------------------------------------
SECURE_SSL_REDIRECT: bool = app_settings.secure_ssl_redirect  # env: SECURE_SSL_REDIRECT
SECURE_HSTS_SECONDS: int = app_settings.secure_hsts_seconds  # env: SECURE_HSTS_SECONDS
SECURE_HSTS_INCLUDE_SUBDOMAINS: bool = (
    app_settings.secure_hsts_include_subdomains
)  # env: SECURE_HSTS_INCLUDE_SUBDOMAINS
SECURE_HSTS_PRELOAD: bool = app_settings.secure_hsts_preload  # env: SECURE_HSTS_PRELOAD
X_FRAME_OPTIONS: str = "DENY"  # constant: защита от clickjacking

# ---------------------------------------------------------------------------
# CORS — from env + динамические Replit-домены
# ---------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS: list[str] = [
    o.strip() for o in app_settings.cors_allowed_origins.split(",") if o.strip()
]  # env: CORS_ALLOWED_ORIGINS

if _replit_dev_domain:
    _co = f"https://{_replit_dev_domain}"
    if _co not in CORS_ALLOWED_ORIGINS:
        CORS_ALLOWED_ORIGINS.append(_co)

for _rd in _replit_domains_raw.split(",") if _replit_domains_raw else []:
    _rd = _rd.strip()
    _co = f"https://{_rd}"
    if _rd and _co not in CORS_ALLOWED_ORIGINS:
        CORS_ALLOWED_ORIGINS.append(_co)  # pragma: no cover

CORS_ALLOW_CREDENTIALS: bool = True  # constant

# ---------------------------------------------------------------------------
# Logging — from env (LOG_LEVEL) + DEBUG-режим
# В DEBUG=True: простой текстовый форматтер (удобно читать в консоли).
# В DEBUG=False (prod/preprod): JSON в stdout (12-factor, совместимо с ELK/Loki/Docker).
# ---------------------------------------------------------------------------
_log_level: str = app_settings.log_level.upper()  # env: LOG_LEVEL

if DEBUG:
    _formatter: str = "simple"
else:
    _formatter = "json"

LOGGING: dict[str, Any] = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {
            "format": "[{levelname}] {name}: {message}",
            "style": "{",
        },
        "json": {
            "()": "logging.Formatter",
            "fmt": '{"time": "%(asctime)s", "level": "%(levelname)s", "logger": "%(name)s", "message": "%(message)s"}',
            "datefmt": "%Y-%m-%dT%H:%M:%S",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": _formatter,
        },
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": _log_level,
            "propagate": False,
        },
        "electronics_network": {
            "handlers": ["console"],
            "level": _log_level,
            "propagate": False,
        },
    },
    "root": {
        "handlers": ["console"],
        "level": _log_level,
    },
}

# ---------------------------------------------------------------------------
# Тестирование — ускоренный хешер паролей
# Bcrypt стоит ~300 мс на каждый UserFactory().
# Под pytest переключаемся на MD5PasswordHasher (<1 мс) — экономим ~0.3 с
# на каждый setUp(), который создаёт пользователя.
# ---------------------------------------------------------------------------
import sys as _sys

if "pytest" in _sys.modules:
    PASSWORD_HASHERS: list[str] = ["django.contrib.auth.hashers.MD5PasswordHasher"]
