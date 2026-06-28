"""
Модели приложения ai_assistant.

AIInteraction       — запись каждого обращения к языковой модели.
KnowledgeDocument   — исходный документ (TXT/PDF) для RAG-индексации.
KnowledgeChunk      — чанк документа с pgvector-эмбеддингом.
SystemInstruction   — административная системная инструкция на scope.
ProductEmbedding    — pgvector-эмбеддинг товара для AI Shop RAG.
ChatSession         — сессия диалога (персистентная история чата).
ChatMessage         — одно сообщение в сессии (role + content).
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import models
from pgvector.django import VectorField

from electronics_network.private_storage import private_storage

User = get_user_model()


# Сценарии (scopes), общие для KnowledgeDocument и SystemInstruction.
# global    — маршрутизатор поверх всех AI-эндпоинтов (одна инструкция на платформу).
# shop      — AI Shop / shopping-advice / chat?context=shop|wishlist.
# b2b       — B2B-портал / chat?context=b2b|rfq, generate-product-description.
# franchise — франчайзинговая аналитика / demand-forecast / chat?context=franchise|dashboard.
# knowledge_base — /api/v1/ai/rag/ask/ — раздел «База знаний».
# agent_* — системные промпты для агентов мультиагентной системы.
SCOPE_CHOICES: list[tuple[str, str]] = [
    ("global", "Global (router)"),
    ("shop", "AI Shop"),
    ("b2b", "B2B portal"),
    ("franchise", "Franchise / dashboard"),
    ("knowledge_base", "Knowledge base"),
    ("agent_router", "Agent: Router"),
    ("agent_diagnost", "Agent: Diagnost"),
    ("agent_requirement_auditor", "Agent: Requirement Auditor"),
    ("agent_researcher", "Agent: Researcher"),
    ("agent_analyst", "Agent: Analyst"),
    ("agent_feature_extractor", "Agent: Feature Extractor"),
    ("agent_ideator", "Agent: Ideator"),
    ("agent_generator", "Agent: Generator"),
    ("agent_critic", "Agent: Critic"),
    ("agent_improver", "Agent: Improver"),
    ("agent_tester", "Agent: Tester"),
    ("agent_structurer", "Agent: Structurer"),
    ("agent_evaluator", "Agent: Evaluator"),
    ("agent_decomposer", "Agent: Decomposer"),
]


class AIInteraction(models.Model):
    """Журнальная запись одного обращения к LLM."""

    provider = models.CharField(
        max_length=50,
        verbose_name="Провайдер",
        db_index=True,
    )
    input_messages = models.JSONField(verbose_name="Входящие сообщения")
    output = models.TextField(verbose_name="Ответ модели", blank=True)
    tokens_input = models.IntegerField(default=0, verbose_name="Токены (вход)")
    tokens_output = models.IntegerField(default=0, verbose_name="Токены (выход)")
    cost_usd = models.DecimalField(
        max_digits=10,
        decimal_places=6,
        default=Decimal("0.000000"),
        verbose_name="Стоимость (USD)",
    )
    latency_ms = models.IntegerField(default=0, verbose_name="Задержка (мс)")
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_interactions",
        verbose_name="Пользователь",
    )
    session_id = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="ID сессии",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Время создания")

    class Meta:
        verbose_name = "AI-взаимодействие"
        verbose_name_plural = "AI-взаимодействия"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        user_label = self.user.username if self.user else "anonymous"
        return f"[{self.provider}] {user_label} @ {self.created_at:%Y-%m-%d %H:%M:%S}"


class KnowledgeDocument(models.Model):
    """
    Исходный документ базы знаний для RAG-индексации.

    Жизненный цикл статуса: PENDING → INDEXING → INDEXED | FAILED.
    Повторная индексация удаляет старые чанки и пересчитывает их.

    Поля видимости:
    - ``scope``      — какой раздел платформы использует документ;
    - ``visibility`` — кто может видеть его при retrieval:
        * PUBLIC      — любой авторизованный пользователь;
        * STAFF_ONLY  — только администраторы/staff.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Ожидает индексации"
        INDEXING = "INDEXING", "Индексируется"
        INDEXED = "INDEXED", "Проиндексирован"
        FAILED = "FAILED", "Ошибка индексации"

    class Format(models.TextChoices):
        TXT = "TXT", "TXT"
        PDF = "PDF", "PDF"

    class Visibility(models.TextChoices):
        PUBLIC = "PUBLIC", "Любой авторизованный"
        STAFF_ONLY = "STAFF_ONLY", "Только администраторы"

    title = models.CharField(max_length=255, verbose_name="Заголовок")
    file = models.FileField(upload_to="knowledge_base/", verbose_name="Файл")
    format = models.CharField(
        max_length=10,
        choices=Format.choices,
        verbose_name="Формат",
    )
    scope = models.CharField(
        max_length=32,
        choices=SCOPE_CHOICES,
        default="knowledge_base",
        db_index=True,
        verbose_name="Сценарий (scope)",
    )
    visibility = models.CharField(
        max_length=20,
        choices=Visibility.choices,
        default=Visibility.PUBLIC,
        db_index=True,
        verbose_name="Видимость",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
        verbose_name="Статус",
    )
    chunks_count = models.IntegerField(default=0, verbose_name="Количество чанков")
    error_message = models.TextField(blank=True, verbose_name="Сообщение об ошибке")
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="knowledge_documents",
        verbose_name="Загрузил",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлён")

    class Meta:
        verbose_name = "Документ базы знаний"
        verbose_name_plural = "Документы базы знаний"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.title} [{self.get_status_display()}]"


class KnowledgeChunk(models.Model):
    """Чанк документа базы знаний с pgvector-эмбеддингом."""

    document = models.ForeignKey(
        KnowledgeDocument,
        on_delete=models.CASCADE,
        related_name="chunks",
        verbose_name="Документ",
    )
    chunk_index = models.IntegerField(verbose_name="Порядковый номер")
    text = models.TextField(verbose_name="Текст чанка")
    embedding = VectorField(
        # Размерность фиксирована миграцией 0002 (по умолчанию 1536).
        # При смене EMBEDDING_DIM обязательно запустить migrate_embedding_dim.
        # Рассинхрон с EMBEDDING_DIM ловится в AppConfig.ready() (_check_embedding_dim_vs_db).
        dimensions=1536,
        verbose_name="Эмбеддинг",
    )
    metadata = models.JSONField(default=dict, blank=True, verbose_name="Метаданные")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")

    class Meta:
        verbose_name = "Чанк документа"
        verbose_name_plural = "Чанки документов"
        ordering = ["document_id", "chunk_index"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "chunk_index"],
                name="uniq_chunk_per_doc",
            )
        ]

    def __str__(self) -> str:
        return f"{self.document.title} #{self.chunk_index}"


class SystemInstruction(models.Model):
    """
    Системная инструкция администратора для AI-эндпоинтов конкретного scope.

    На каждый scope существует **одна** запись (UniqueConstraint).
    Поля:
    - ``text`` — текст инструкции, вводится через textarea;
    - ``file`` — опциональный файл (TXT/PDF), сохраняется в private storage;
      его извлечённый текст конкатенируется с ``text`` и подмешивается
      в system-prompt;
    - ``is_active`` — глобальный выключатель (без удаления записи).

    Файл сохраняется через ``PrivateFileSystemStorage``: лежит в
    ``BASE_DIR/private_media/system_instructions/`` и **не** доступен
    по публичному ``MEDIA_URL``. Скачать может только админ через
    защищённый view.
    """

    scope = models.CharField(
        max_length=32,
        choices=SCOPE_CHOICES,
        unique=True,
        db_index=True,
        verbose_name="Scope",
    )
    text = models.TextField(blank=True, verbose_name="Текст инструкции")
    file = models.FileField(
        upload_to="system_instructions/",
        storage=private_storage,
        blank=True,
        verbose_name="Файл (TXT/PDF)",
    )
    is_active = models.BooleanField(default=True, verbose_name="Активна")
    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="system_instructions",
        verbose_name="Кто менял",
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлено")

    class Meta:
        verbose_name = "Системная инструкция"
        verbose_name_plural = "Системные инструкции"
        ordering = ["scope"]

    def __str__(self) -> str:
        flag = "✓" if self.is_active else "✗"
        return f"{flag} {self.scope}"


class ProductEmbedding(models.Model):
    """
    pgvector-эмбеддинг товара для RAG-поиска в AI Shop.

    Создаётся командой ``build_embeddings`` и обновляется автоматически
    через post_save-сигнал при изменении ``Product.description`` или ``Product.name``.
    Один товар — одна запись (OneToOne).
    """

    product = models.OneToOneField(
        "network.Product",
        on_delete=models.CASCADE,
        related_name="embedding",
        verbose_name="Товар",
    )
    embedding = VectorField(
        dimensions=1536,
        verbose_name="Эмбеддинг",
    )
    text_snapshot = models.TextField(
        verbose_name="Текст, из которого построен эмбеддинг",
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлён")

    class Meta:
        verbose_name = "Эмбеддинг товара"
        verbose_name_plural = "Эмбеддинги товаров"

    def __str__(self) -> str:
        return f"Embedding({self.product_id})"


class ChatSession(models.Model):
    """
    Персистентная сессия диалога пользователя с AI-чатом.

    Привязана к пользователю и контексту (shop / b2b / franchise / general).
    ``session_key`` — внешний UUID, который клиент получает в первом ответе
    и передаёт в последующих запросах для загрузки истории.

    ``product_id`` — опциональный FK на ``network.Product``. Сохраняется при первом
    обращении (или при явном указании в последующих запросах) и автоматически
    используется при возобновлении сессии, если клиент не прислал свой product_id.
    """

    session_key = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        db_index=True,
        verbose_name="Ключ сессии (UUID)",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="chat_sessions",
        verbose_name="Пользователь",
    )
    context = models.CharField(
        max_length=32,
        blank=True,
        default="",
        verbose_name="Контекст (shop / b2b / general …)",
    )
    product = models.ForeignKey(
        "network.Product",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="chat_sessions",
        verbose_name="Товар (контекст карточки)",
        help_text=(
            "Товар, открытый пользователем при создании сессии. "
            "Используется при возобновлении, если клиент не прислал product_id."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создана")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлена")

    class Meta:
        verbose_name = "Сессия чата"
        verbose_name_plural = "Сессии чата"
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"Session({self.session_key}) user={self.user_id} ctx={self.context or '—'}"


class AgentPipeline(models.Model):
    """
    Мультиагентный pipeline для обработки задачи пользователя.

    Жизненный цикл статуса:
    PENDING → AWAITING_REPLY | RUNNING → COMPLETED | FAILED.

    ``plan`` — JSON-словарь с состоянием оркестратора:
    - ``clarification_history`` — история диалога с Diagnost.
    - ``assumptions``           — предположения при отказе от уточнений.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Ожидает запуска"
        AWAITING_REPLY = "AWAITING_REPLY", "Ожидает ответа пользователя"
        RUNNING = "RUNNING", "Выполняется"
        COMPLETED = "COMPLETED", "Завершён"
        FAILED = "FAILED", "Ошибка"

    task = models.TextField(verbose_name="Задача пользователя")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
        verbose_name="Статус",
    )
    plan = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Состояние оркестратора",
    )
    result = models.TextField(blank=True, verbose_name="Финальный результат")
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="agent_pipelines",
        verbose_name="Создал",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлён")

    class Meta:
        verbose_name = "Агентный pipeline"
        verbose_name_plural = "Агентные pipeline'ы"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        short_task = self.task[:60] + "…" if len(self.task) > 60 else self.task
        return f"Pipeline#{self.pk} [{self.status}] {short_task}"


class AgentStep(models.Model):
    """
    Один шаг мультиагентного pipeline — вызов конкретного агента.

    ``agent_name`` — имя агента из реестра (diagnost, analyst, generator, …).
    ``input``      — JSON-снимок контекста на входе агента.
    ``output``     — текстовый вывод агента.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Ожидает"
        RUNNING = "RUNNING", "Выполняется"
        COMPLETED = "COMPLETED", "Завершён"
        FAILED = "FAILED", "Ошибка"
        SKIPPED = "SKIPPED", "Пропущен"

    pipeline = models.ForeignKey(
        AgentPipeline,
        on_delete=models.CASCADE,
        related_name="steps",
        verbose_name="Pipeline",
    )
    agent_name = models.CharField(
        max_length=64,
        db_index=True,
        verbose_name="Имя агента",
    )
    input = models.JSONField(default=dict, blank=True, verbose_name="Входной контекст")
    output = models.TextField(blank=True, verbose_name="Вывод агента")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
        verbose_name="Статус",
    )
    order = models.IntegerField(default=0, verbose_name="Порядковый номер")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Завершён",
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлён")

    class Meta:
        verbose_name = "Шаг агентного pipeline"
        verbose_name_plural = "Шаги агентного pipeline"
        ordering = ["pipeline_id", "order"]

    def __str__(self) -> str:
        return f"Step#{self.pk} [{self.agent_name}] pipeline={self.pipeline_id}"


class ChatMessage(models.Model):
    """Одно сообщение в сессии чата."""

    class Role(models.TextChoices):
        USER = "user", "Пользователь"
        ASSISTANT = "assistant", "Ассистент"

    session = models.ForeignKey(
        ChatSession,
        on_delete=models.CASCADE,
        related_name="messages",
        verbose_name="Сессия",
    )
    role = models.CharField(
        max_length=16,
        choices=Role.choices,
        verbose_name="Роль",
    )
    content = models.TextField(verbose_name="Текст сообщения")
    was_complex = models.BooleanField(
        null=True,
        blank=True,
        verbose_name="Классифицирован как сложный",
        help_text="True = классификатор отправил вопрос в агентный пайплайн, False = быстрый ответ.",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")

    class Meta:
        verbose_name = "Сообщение чата"
        verbose_name_plural = "Сообщения чата"
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"[{self.role}] session={self.session_id} @ {self.created_at:%H:%M:%S}"


class ChatMessageFeedback(models.Model):
    """
    Обратная связь пользователя (👍/👎) на конкретное сообщение ассистента.

    Позволяет логировать мисклассификации и со временем улучшать маршрутизатор
    _classify_chat_message() на основе накопленных данных.

    Поле ``expected_pipeline``:
    - True  = пользователь ожидал глубокий (агентный) анализ;
    - False = пользователь ожидал быстрый ответ;
    - None  = пользователь не указал ожидание (только vote).
    """

    class Vote(models.TextChoices):
        UP = "up", "👍 Полезно"
        DOWN = "down", "👎 Не полезно"

    message = models.OneToOneField(
        ChatMessage,
        on_delete=models.CASCADE,
        related_name="feedback",
        verbose_name="Сообщение",
    )
    vote = models.CharField(
        max_length=8,
        choices=Vote.choices,
        db_index=True,
        verbose_name="Оценка",
    )
    expected_pipeline = models.BooleanField(
        null=True,
        blank=True,
        verbose_name="Ожидал агентный анализ?",
        help_text="True — пользователь ожидал глубокий ответ; False — быстрый; None — не указано.",
    )
    context = models.CharField(
        max_length=32,
        blank=True,
        db_index=True,
        verbose_name="Контекст чата",
    )
    was_complex = models.BooleanField(
        null=True,
        blank=True,
        verbose_name="Классифицирован как сложный?",
        help_text="Значение флага из _classify_chat_message() на момент ответа.",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")

    class Meta:
        verbose_name = "Обратная связь (чат)"
        verbose_name_plural = "Обратная связь (чат)"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.vote} msg={self.message_id} ctx={self.context or '—'}"

    @property
    def is_misclassified(self) -> bool:
        """True если was_complex не совпадает с expected_pipeline."""
        if self.expected_pipeline is None or self.was_complex is None:
            return False
        return self.was_complex != self.expected_pipeline


class ClassifierKeyword(models.Model):
    """
    Ключевое слово для _classify_chat_message(), управляемое из Django-admin.

    Даёт возможность обновлять списки ключевых слов без деплоя:
    при каждом вызове классификатора слова из этой таблицы
    объединяются со встроенными константами (_COMPLEX_STRONG_KEYWORDS /
    _COMPLEX_MODERATE_KEYWORDS).

    ``strength``:
    - strong   → срабатывает всегда, независимо от контекста;
    - moderate → только в аналитических контекстах (b2b/franchise/org/…).
    """

    class Strength(models.TextChoices):
        STRONG = "strong", "Сильное (всегда → pipeline)"
        MODERATE = "moderate", "Умеренное (только в аналитических контекстах)"

    keyword = models.CharField(
        max_length=200,
        unique=True,
        db_index=True,
        verbose_name="Ключевое слово / фраза",
    )
    strength = models.CharField(
        max_length=16,
        choices=Strength.choices,
        db_index=True,
        verbose_name="Сила срабатывания",
    )
    is_active = models.BooleanField(default=True, db_index=True, verbose_name="Активно")
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="classifier_keywords",
        verbose_name="Добавил",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Добавлено")

    class Meta:
        verbose_name = "Ключевое слово классификатора"
        verbose_name_plural = "Ключевые слова классификатора"
        ordering = ["strength", "keyword"]

    def __str__(self) -> str:
        flag = "✓" if self.is_active else "✗"
        return f"{flag} [{self.strength}] {self.keyword}"
