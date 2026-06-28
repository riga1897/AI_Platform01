"""
Типизированная конфигурация проекта через pydantic-settings.

Читает значения из переменных окружения и .env-файла.
settings.py получает все параметры через app_settings.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """
    Все параметры приложения читаются из переменных окружения (или .env-файла).

    Правило именования:
        поле в классе  →  переменная окружения
        secret_key     →  SECRET_KEY
        db_host        →  DB_HOST
        max_active_sessions → MAX_ACTIVE_SESSIONS
        ... и т.д. (upper_snake_case)

    Значения, указанные ниже, — дефолты на случай отсутствия переменной.
    В продакшне КАЖДЫЙ параметр должен быть задан явно через .env / Secrets.
    Шаблоны .env.example (Windows) и .env.docker (Windows+Docker) содержат
    полный список с пояснениями.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    secret_key: str = "your-secret-key-here-change-in-production-min-50-characters-long"
    allowed_hosts: str = "*"
    csrf_trusted_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    # --- Django: основные ---
    # ENV: DEBUG, SECRET_KEY, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS
    debug: bool = False

    # --- База данных ---
    # ENV: DATABASE_URL (приоритет) или DB_ENGINE / DB_NAME / DB_USER / DB_PASSWORD / DB_HOST / DB_PORT
    database_url: str = ""
    db_engine: str = ""
    db_name: str = ""
    db_user: str = ""
    db_password: str = ""
    db_host: str = ""
    db_port: str = ""
    # Отдельный DSN только для pytest: роль с правом CREATE EXTENSION vector
    # (в Docker-образе postgres пользователь POSTGRES_USER — суперпользователь;
    # локально часто нужен postgres://... если основной DB_USER ограничен).
    test_database_url: str = ""

    # --- Локализация ---
    # ENV: TIME_ZONE, LANGUAGE_CODE
    time_zone: str = "Europe/Moscow"
    language_code: str = "ru-ru"

    # --- Окружение и AI ---
    # ENV: ENVIRONMENT, AI_PROVIDER
    ai_provider: Literal["openai", "yandexgpt", "gigachat", "openai_compatible"] = "openai"
    environment: Literal["dev", "preprod", "prod"] = "dev"

    # --- AI-ключи провайдеров ---
    # ENV: OPENAI_API_KEY, YANDEX_API_KEY, YANDEX_FOLDER_ID,
    #      GIGACHAT_CREDENTIALS, LOCAL_LLM_BASE_URL, LOCAL_LLM_API_KEY, LOCAL_LLM_MODEL
    # Задаются только для нужного провайдера; остальные можно оставить пустыми.
    openai_api_key: str = ""
    yandex_api_key: str = ""
    yandex_folder_id: str = ""
    gigachat_credentials: str = ""
    local_llm_base_url: str = "http://localhost:1234/v1"
    # API-ключ для openai_compatible провайдера.
    # LM Studio/Ollama не требуют реального ключа — любая строка подходит.
    # Groq/OpenRouter: реальный ключ (gsk_... / sk-or-...).
    local_llm_api_key: str = "lm-studio"
    # Имя модели в формате провайдера.
    # LM Studio/Ollama: "local-model" (подхватит загруженную модель).
    # Groq: "llama-3.3-70b-versatile", "llama-3.1-8b-instant", "mixtral-8x7b-32768".
    # OpenRouter: "deepseek/deepseek-r1:free", "meta-llama/llama-3.3-70b-instruct:free".
    local_llm_model: str = "local-model"

    # --- RAG / эмбеддинги ---
    # ENV: RAG_ENABLED, EMBEDDING_PROVIDER, EMBEDDING_MODEL, EMBEDDING_DIM,
    #      RAG_CHUNK_SIZE, RAG_CHUNK_OVERLAP, RAG_TOP_K, RAG_SCORE_THRESHOLD
    # EMBEDDING_PROVIDER: openai | openai_compatible | yandexgpt | gigachat | fake | auto.
    # По умолчанию "auto" — наследует выбор у AI_PROVIDER.
    # При AI_PROVIDER=yandexgpt → Yandex textEmbedding API (EMBEDDING_DIM=256 рекомендуется).
    # При AI_PROVIDER=gigachat  → GigaChat Embeddings API  (EMBEDDING_DIM=1024 рекомендуется).
    # Значение "fake" — только для тестов и локальной отладки без сети.
    # EMBEDDING_DIM фиксирована миграцией (по умолчанию 1536 = text-embedding-3-small).
    # При смене размерности обязательна новая миграция и переиндексация документов.
    # RAG_SCORE_THRESHOLD — максимальная cosine distance (0..2) для попадания в ответ;
    # при отсутствии валидных чанков /api/v1/ai/rag/ask/ возвращает fallback-ответ.
    rag_enabled: bool = True
    embedding_provider: Literal["openai", "openai_compatible", "yandexgpt", "gigachat", "fake", "auto"] = "auto"
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536
    rag_chunk_size: int = 500
    rag_chunk_overlap: int = 50
    rag_top_k: int = 5
    # ВАЖНО: «threshold» здесь — МАКСИМАЛЬНАЯ cosine distance (∈ [0, 2]),
    # а не минимальный similarity-score.  Чанк проходит, если distance ≤
    # threshold.  Меньше → строже фильтр.  0.5 — разумный дефолт
    # «релевантно/нет».  При отсутствии прошедших чанков /api/v1/ai/rag/ask/
    # возвращает fallback-ответ без вызова LLM.  Соответствующий «score»
    # в API-ответе считается как 1 - distance (см. chunks_meta).
    rag_score_threshold: float = 0.5
    # Размер батча эмбеддингов: чанки документа отправляются провайдеру
    # пачками по N штук, чтобы не упереться в лимит payload/токенов
    # на больших документах.  0 → один общий вызов (legacy).
    rag_embed_batch_size: int = 64

    # --- Embedding retry (Yandex / GigaChat embedding HTTP-вызовы) ---
    # ENV: EMBEDDING_RETRY_ATTEMPTS, EMBEDDING_RETRY_BACKOFF_BASE
    # EMBEDDING_RETRY_ATTEMPTS — максимальное число попыток (включая первую).
    # EMBEDDING_RETRY_BACKOFF_BASE — база для экспоненциальной паузы (секунды).
    # Пауза = backoff_base * 2^(attempt-1): 1 с, 2 с, 4 с, …
    # При HTTP 429 пауза берётся из заголовка Retry-After (если есть), иначе
    # используется рассчитанное значение.
    embedding_retry_attempts: int = 3
    embedding_retry_backoff_base: float = 1.0

    # --- LLM chat retry (YandexGPT / GigaChat chat HTTP-вызовы) ---
    # ENV: LLM_RETRY_ATTEMPTS, LLM_RETRY_BACKOFF_BASE
    # Те же транзитные ошибки (429/503/OSError) затрагивают chat-эндпоинты.
    # Логика идентична embedding-retry; настраивается независимо.
    llm_retry_attempts: int = 3
    llm_retry_backoff_base: float = 1.0

    # --- RAG: лимиты ad-hoc вложений и SystemInstruction-файлов ---
    # ENV: RAG_ADHOC_MAX_BYTES, RAG_ADHOC_TEXT_LIMIT,
    #      RAG_INSTRUCTION_MAX_BYTES, RAG_INSTRUCTION_TEXT_LIMIT
    # ad-hoc — файл, приложенный пользователем к одному вопросу (не сохраняется).
    # instruction — файл системной инструкции (сохраняется в private_media).
    rag_adhoc_max_bytes: int = 5_242_880  # 5 МБ
    rag_adhoc_text_limit: int = 12_000
    rag_instruction_max_bytes: int = 3_145_728  # 3 МБ
    rag_instruction_text_limit: int = 10_000

    # --- AI: PII-редактирование журнала ---
    # ENV: AI_LOG_REDACT, AI_LOG_INPUT_MAX_CHARS
    # При сохранении AIInteraction каждое сообщение `content` обрезается
    # до AI_LOG_INPUT_MAX_CHARS символов (помечается truncated=True).
    # Содержимое ad-hoc вложений и KB-чанков в input_messages НЕ копируется —
    # только meta (имя/размер/IDs). Снижает PII-утечки в БД.
    ai_log_redact: bool = True
    ai_log_input_max_chars: int = 2000

    # --- Суперпользователь ---
    # ENV: DJANGO_SUPERUSER_USERNAME, DJANGO_SUPERUSER_EMAIL, DJANGO_SUPERUSER_PASSWORD
    django_superuser_username: str = ""
    django_superuser_email: str = ""
    django_superuser_password: str = ""

    # --- Email-верификация ---
    # ENV: ACCOUNT_EMAIL_VERIFICATION ("none" | "optional" | "mandatory")
    # В dev/preprod: "optional" — emails в console, вход без подтверждения.
    # В prod: принудительно "mandatory" (см. model_validator ниже).
    account_email_verification: Literal["none", "optional", "mandatory"] = "optional"

    # --- Email backend ---
    # ENV: EMAIL_PROVIDER — выбор бэкенда: "smtp" | "sendgrid" | "mailgun".
    # smtp      — прямой SMTP (EMAIL_HOST + USER + PASSWORD; если EMAIL_HOST пуст → console).
    # sendgrid  — django-anymail с SendGrid API (SENDGRID_API_KEY обязателен).
    # mailgun   — django-anymail с Mailgun API (MAILGUN_API_KEY + MAILGUN_DOMAIN обязательны).
    # ENV: EMAIL_HOST, EMAIL_PORT, EMAIL_USE_TLS, EMAIL_USE_SSL,
    #      EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, DEFAULT_FROM_EMAIL, EMAIL_SUBJECT_PREFIX
    # Если EMAIL_PROVIDER=smtp и EMAIL_HOST не задан — используется console backend (dev).
    # Для SendGrid/Mailgun django-anymail должен быть установлен (poetry add django-anymail).
    email_provider: Literal["smtp", "sendgrid", "mailgun"] = "smtp"
    email_host: str = ""
    email_port: int = 587
    email_use_tls: bool = True
    email_use_ssl: bool = False
    email_host_user: str = ""
    email_host_password: str = ""
    default_from_email: str = ""
    email_subject_prefix: str = ""
    # --- ESP API keys (SendGrid / Mailgun) ---
    # ENV: SENDGRID_API_KEY — API-ключ SendGrid (только при EMAIL_PROVIDER=sendgrid).
    # ENV: MAILGUN_API_KEY  — API-ключ Mailgun  (только при EMAIL_PROVIDER=mailgun).
    # ENV: MAILGUN_DOMAIN   — отправляющий домен Mailgun (например, mg.example.ru).
    sendgrid_api_key: str = ""
    mailgun_api_key: str = ""
    mailgun_domain: str = ""

    # --- JWT ---
    # ENV: JWT_ACCESS_TOKEN_MINUTES, JWT_REFRESH_TOKEN_DAYS
    # Время жизни access-токена (минуты) и refresh-токена (дни).
    # В dev можно увеличить для удобства; в prod — держать минимальным.
    jwt_access_token_minutes: int = 60
    jwt_refresh_token_days: int = 7

    # --- Лимит активных сессий ---
    # ENV: MAX_ACTIVE_SESSIONS
    # Максимальное число одновременно активных refresh-токенов на пользователя.
    # При превышении лимита старейший токен автоматически блэклистируется.
    max_active_sessions: int = 5

    # --- Django internals / static & media ---
    # ENV: STATIC_URL, STATIC_ROOT, STATICFILES_STORAGE, MEDIA_URL, MEDIA_ROOT, DEFAULT_AUTO_FIELD,
    #      USE_I18N, USE_TZ
    static_url: str = "static/"
    static_root: str = "staticfiles"
    staticfiles_storage: str = "whitenoise.storage.CompressedManifestStaticFilesStorage"
    media_url: str = "media/"
    media_root: str = "media"
    default_auto_field: str = "django.db.models.BigAutoField"
    use_i18n: bool = True
    use_tz: bool = True

    # --- CSRF / Session cookies ---
    # ENV: CSRF_COOKIE_SAMESITE, CSRF_COOKIE_SECURE, SESSION_COOKIE_SAMESITE, SESSION_COOKIE_SECURE
    # Replit и prod (HTTPS): "None" + True — обязательно для iframe и cross-site запросов.
    # Локальная разработка (http): "Lax" + False — иначе Secure-cookies не отправляются по http.
    csrf_cookie_samesite: str = "None"
    csrf_cookie_secure: bool = True
    session_cookie_samesite: str = "None"
    session_cookie_secure: bool = True

    # --- Security headers (HTTPS / VPS с реальным TLS) ---
    # ENV: SECURE_SSL_REDIRECT, SECURE_HSTS_SECONDS, SECURE_HSTS_INCLUDE_SUBDOMAINS, SECURE_HSTS_PRELOAD
    # По умолчанию выключены — не включать в Replit/dev.
    # Включать только на VPS с TLS-терминацией на уровне nginx/caddy, а не Django.
    secure_ssl_redirect: bool = False
    secure_hsts_seconds: int = 0
    secure_hsts_include_subdomains: bool = False
    secure_hsts_preload: bool = False

    # --- CORS ---
    # ENV: CORS_ALLOWED_ORIGINS — список через запятую.
    # Replit-домены добавляются динамически в settings.py поверх этого списка.
    cors_allowed_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    # --- Throttling (DRF) ---
    # ENV: THROTTLE_ANON, THROTTLE_USER, THROTTLE_LOGIN, THROTTLE_2FA, THROTTLE_REGISTRATION
    # Базовые лимиты запросов: анонимы и авторизованные пользователи.
    # AI-эндпоинты получат отдельный scope в этапе 1.5.
    throttle_anon: str = "100/day"
    throttle_user: str = "1000/day"
    # THROTTLE_LOGIN: дефолт "10/hour" (безопасный baseline).
    # Для локального stress/dev можно поднять через env, например "30/hour".
    throttle_login: str = "10/hour"
    # THROTTLE_2FA: лимит для /auth/2fa/verify/ и /auth/2fa/disable/.
    # Защищает от перебора 6-значных TOTP-кодов (10^6 комбинаций).
    # При 10/hour атака перебором займёт ~11 лет — практически непреодолимо.
    throttle_2fa: str = "10/hour"
    # THROTTLE_REGISTRATION: лимит для POST /auth/registration/.
    # Защищает от флуда фиктивных регистраций и спама invite-email.
    # В dev можно повысить; в prod рекомендуется ≤5/hour.
    throttle_registration: str = "5/hour"
    # THROTTLE_AI: общий лимит на все AI-эндпоинты (ping, chat, shopping-advice,
    # generate-product-description, demand-forecast, rag/ask, rag/search,
    # system-instructions). Применяется на каждого пользователя через
    # ScopedRateThrottle. Защищает LLM-расходы от случайного и злонамеренного
    # «затопления». В dev можно повысить до "1000/hour".
    throttle_ai: str = "60/hour"

    # --- Маркетплейсы: API-токены ---
    # ENV: WB_API_TOKEN, OZON_CLIENT_ID, OZON_API_KEY,
    #      YANDEX_MARKET_TOKEN, YANDEX_MARKET_CAMPAIGN_ID,
    #      MEGAMARKET_TOKEN, ALIEXPRESS_APP_KEY, ALIEXPRESS_APP_SECRET,
    #      AVITO_CLIENT_ID, AVITO_CLIENT_SECRET, KE_API_TOKEN
    # Заполняйте только для нужных маркетплейсов; остальные оставьте пустыми.
    # При пустом токене клиент возвращает is_configured()=False и не вызывает API.
    wb_api_token: str = ""
    ozon_client_id: str = ""
    ozon_api_key: str = ""
    yandex_market_token: str = ""
    yandex_market_campaign_id: str = ""
    megamarket_token: str = ""
    aliexpress_app_key: str = ""
    aliexpress_app_secret: str = ""
    avito_client_id: str = ""
    avito_client_secret: str = ""
    avito_user_id: str = ""
    # --- Avito autoload retry (временные ошибки эндпоинта отчёта) ---
    # ENV: AVITO_AUTOLOAD_RETRY_ATTEMPTS
    # Максимальное число попыток запроса к /autoload/v1/.../last_report/
    # (включая первую). При временных ошибках (не 401/403) делает повтор
    # с экспоненциальной паузой: 1 с, 2 с, 4 с, …
    # WARNING логируется только после исчерпания всех попыток.
    avito_autoload_retry_attempts: int = 3
    ke_api_token: str = ""

    # --- Demand signals (network-wide wishlist aggregates) ---
    # ENV: DEMAND_SIGNAL_WINDOW_DAYS, DEMAND_SIGNAL_MIN_COUNT, DEMAND_SIGNAL_MAX_LIMIT
    # window_days — окно агрегации (дни) по умолчанию (макс 365 на view).
    # min_count — нижняя граница k-anonymity. Жёстко не ниже 5; даже если задать
    # меньше через env, view всё равно применяет max(value, 5).
    # max_limit — максимальное число строк в одном ответе.
    demand_signal_window_days: int = 30
    demand_signal_min_count: int = 5
    demand_signal_max_limit: int = 200

    # --- Логирование ---
    # ENV: LOG_LEVEL
    # Уровень логирования: DEBUG, INFO, WARNING, ERROR, CRITICAL.
    log_level: str = "INFO"

    # --- Swagger / ReDoc protection ---
    # /api/schema/, /api/docs/, /api/redoc/ доступны только администраторам
    # (is_staff=True или profile.account_type=ADMIN).
    # Дополнительно: если заданы оба SPECTACULAR_DOCS_USERNAME и
    # SPECTACULAR_DOCS_PASSWORD — docs_auth.py принимает HTTP Basic Auth
    # с этими учётными данными (удобно для CI/CD и автоматизации без JWT).
    # При пустых значениях (дефолт) Basic Auth не активируется.
    # ENV: SPECTACULAR_DOCS_USERNAME, SPECTACULAR_DOCS_PASSWORD
    spectacular_docs_username: str = ""
    spectacular_docs_password: str = ""

    # --- Sentry (error tracking) ---
    # ENV: SENTRY_DSN, SENTRY_ENVIRONMENT, SENTRY_TRACES_SAMPLE_RATE
    # Если SENTRY_DSN не задан — Sentry полностью выключен (dev-friendly).
    # SENTRY_ENVIRONMENT по умолчанию берётся из ENVIRONMENT, можно переопределить.
    # SENTRY_TRACES_SAMPLE_RATE: 0.0 — без трейсов, 0.1 — 10% запросов, 1.0 — все.
    sentry_dsn: str = ""
    sentry_environment: str = ""
    sentry_traces_sample_rate: float = 0.1
    # SENTRY_RELEASE: версия релиза для группировки ошибок (например, git SHA или
    # тег). Дефолт пусто — события идут без release. В CI/деплое заполняется
    # автоматически, в dev можно оставить пустым.
    sentry_release: str = ""

    # --- Платёжный провайдер ---
    # ENV: PAYMENT_PROVIDER
    # sbp_mock — тестовый режим СБП (без реальных денег), отображается баннер.
    # При добавлении боевого провайдера добавьте новый класс в payments/providers.py
    # и обновите значение PAYMENT_PROVIDER в env.
    payment_provider: str = "sbp_mock"

    # --- Celery / фоновые задачи ---
    # ENV: CELERY_BROKER_URL
    # По умолчанию "memory://" — подходит для dev/Replit (без Redis, задачи выполняются
    # в памяти процесса Django).  В production задать явно:
    # CELERY_BROKER_URL=redis://redis:6379/0
    celery_broker_url: str = "memory://"

    # --- Chat session: лимит сообщений ---
    # ENV: CHAT_SESSION_MAX_MESSAGES
    # Максимальное число сообщений в одной chat-сессии.
    # После сохранения новой пары (user + assistant) старейшие сообщения
    # удаляются так, чтобы общее количество не превышало этого лимита.
    # 0 — лимит отключён (все сообщения хранятся бессрочно).
    chat_session_max_messages: int = 200

    # --- AI: кэш статуса провайдера ---
    # ENV: AI_PROVIDER_STATUS_CACHE_TTL
    # Время жизни кэшированного результата GET /api/v1/ai/provider-status/ в секундах.
    # При каждом dashboard-запросе статус возвращается из кэша (без реального ping к LLM),
    # а кэш обновляется не чаще одного раза в TTL секунд.
    # 0 — кэширование отключено (каждый запрос выполняет live ping).
    ai_provider_status_cache_ttl: int = 60

    # --- AI: ретрай агентов при пустом ответе LLM ---
    # ENV: AGENT_MAX_RETRIES
    # Максимальное число повторных попыток (не считая первую) при получении пустого
    # ответа от LLM-провайдера в BaseAgent.run().  Пауза между попытками —
    # экспоненциальная: AGENT_RETRY_BACKOFF_BASE * 2^(attempt) секунд.
    # 0 — повторов нет, ошибка пробрасывается сразу.
    # ENV: AGENT_RETRY_BACKOFF_BASE — база паузы (секунды).
    agent_max_retries: int = Field(default=2, ge=0)
    agent_retry_backoff_base: float = Field(default=1.0, ge=0.0)

    # --- Платформа / SaaS / демо (готовность к витрине и будущему API) ---
    # ENV: ENABLE_PLATFORM_ADMIN, ENABLE_SAAS_MODULES, ENABLE_DEMO_MODE, ENABLE_PAYMENTS,
    #      ENABLE_SBP, ENABLE_YOOKASSA, ENABLE_TBANK, ENABLE_CLOUDPAYMENTS,
    #      DEFAULT_COUNTRY, DEFAULT_CURRENCY, DEFAULT_LANGUAGE
    # Дефолты консервативные: демо-режим и сторонние PSP выключены до явного включения в .env.
    enable_platform_admin: bool = False
    enable_saas_modules: bool = False
    enable_demo_mode: bool = False
    enable_payments: bool = True
    enable_sbp: bool = True
    enable_yookassa: bool = False
    enable_tbank: bool = False
    enable_cloudpayments: bool = False
    default_country: str = "RU"
    default_currency: str = "RUB"
    default_language: str = "ru"

    _PLACEHOLDER_SECRET_KEY: str = "your-secret-key-here-change-in-production-min-50-characters-long"
    _MIN_SUPERUSER_PASSWORD_LENGTH: int = 12

    @model_validator(mode="after")
    def enforce_prod_security(self) -> AppSettings:
        """
        Проверки безопасности для prod-среды (fail-fast).

        1. SECRET_KEY не может быть пустым или равным дефолтному placeholder-значению
           в prod — риск компрометации сессий, CSRF и подписей.

        2. ALLOWED_HOSTS не может быть "*" или пустым в prod — риск Host header injection.
           Приложение не стартует, пока не задан конкретный домен.

        3. Email-верификация принудительно переключается на "mandatory" в prod.
           Это исключает небезопасный деплой с незаверифицированными пользователями
           даже при ошибочной конфигурации.

        4. CELERY_BROKER_URL не должен использовать SQLAlchemy-транспорт (sqla+)
           в prod — он не поддерживает visibility_timeout и менее эффективен
           при высокой нагрузке. Используйте Redis: redis://redis:6379/0.

        5. Если DJANGO_SUPERUSER_USERNAME или DJANGO_SUPERUSER_EMAIL заданы в prod,
           DJANGO_SUPERUSER_PASSWORD обязан быть непустым и содержать не менее
           12 символов. Пустой или слишком короткий пароль делает автоматически
           созданный admin-аккаунт либо нерабочим, либо тривиально взламываемым.

        В dev/preprod пункты 1–5 не действуют.
        """
        if self.environment == "prod":
            if not self.secret_key or self.secret_key == self._PLACEHOLDER_SECRET_KEY:
                raise ValueError(
                    "SECRET_KEY не может быть пустым или равным значению по умолчанию "
                    "в production. Задайте уникальный SECRET_KEY через env или Secrets."
                )
            if self.allowed_hosts.strip() in ("*", ""):
                raise ValueError(
                    "ALLOWED_HOSTS не может быть '*' или пустым в production. "
                    "Задайте явный список доменов, например: "
                    "ALLOWED_HOSTS=your-domain.ru,www.your-domain.ru"
                )
            if self.account_email_verification in ("none", "optional"):
                self.account_email_verification = "mandatory"
            if self.celery_broker_url.startswith("sqla+"):
                raise ValueError(
                    "CELERY_BROKER_URL использует SQLAlchemy-транспорт (sqla+), "
                    "который не рекомендуется для production из-за отсутствия "
                    "visibility_timeout и низкой производительности при высокой нагрузке. "
                    "Задайте Redis: CELERY_BROKER_URL=redis://redis:6379/0"
                )
            if self.django_superuser_username or self.django_superuser_email:
                if not self.django_superuser_password:
                    raise ValueError(
                        "DJANGO_SUPERUSER_PASSWORD не задан, но DJANGO_SUPERUSER_USERNAME "
                        "или DJANGO_SUPERUSER_EMAIL указаны. В production пустой пароль "
                        "суперпользователя недопустим: аккаунт будет нерабочим или "
                        "тривиально взламываемым. Задайте надёжный пароль (минимум "
                        f"{self._MIN_SUPERUSER_PASSWORD_LENGTH} символов) через "
                        "DJANGO_SUPERUSER_PASSWORD в env или Secrets."
                    )
                if len(self.django_superuser_password) < self._MIN_SUPERUSER_PASSWORD_LENGTH:
                    raise ValueError(
                        f"DJANGO_SUPERUSER_PASSWORD слишком короткий "
                        f"({len(self.django_superuser_password)} символов). "
                        f"В production требуется минимум {self._MIN_SUPERUSER_PASSWORD_LENGTH} символов. "
                        "Задайте надёжный пароль через DJANGO_SUPERUSER_PASSWORD в env или Secrets."
                    )

        return self


app_settings = AppSettings()
