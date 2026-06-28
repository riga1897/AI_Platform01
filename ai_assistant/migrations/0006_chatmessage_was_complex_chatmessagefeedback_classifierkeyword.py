from __future__ import annotations

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("ai_assistant", "0005_agentstep_completed_at"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="chatmessage",
            name="was_complex",
            field=models.BooleanField(
                blank=True,
                null=True,
                verbose_name="Классифицирован как сложный",
                help_text="True = классификатор отправил вопрос в агентный пайплайн, False = быстрый ответ.",
            ),
        ),
        migrations.CreateModel(
            name="ChatMessageFeedback",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "message",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="feedback",
                        to="ai_assistant.chatmessage",
                        verbose_name="Сообщение",
                    ),
                ),
                (
                    "vote",
                    models.CharField(
                        choices=[("up", "👍 Полезно"), ("down", "👎 Не полезно")],
                        db_index=True,
                        max_length=8,
                        verbose_name="Оценка",
                    ),
                ),
                (
                    "expected_pipeline",
                    models.BooleanField(
                        blank=True,
                        null=True,
                        verbose_name="Ожидал агентный анализ?",
                        help_text="True — пользователь ожидал глубокий ответ; False — быстрый; None — не указано.",
                    ),
                ),
                (
                    "context",
                    models.CharField(
                        blank=True,
                        db_index=True,
                        max_length=32,
                        verbose_name="Контекст чата",
                    ),
                ),
                (
                    "was_complex",
                    models.BooleanField(
                        blank=True,
                        null=True,
                        verbose_name="Классифицирован как сложный?",
                        help_text="Значение флага из _classify_chat_message() на момент ответа.",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Создано")),
            ],
            options={
                "verbose_name": "Обратная связь (чат)",
                "verbose_name_plural": "Обратная связь (чат)",
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="ClassifierKeyword",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "keyword",
                    models.CharField(
                        db_index=True,
                        max_length=200,
                        unique=True,
                        verbose_name="Ключевое слово / фраза",
                    ),
                ),
                (
                    "strength",
                    models.CharField(
                        choices=[
                            ("strong", "Сильное (всегда → pipeline)"),
                            ("moderate", "Умеренное (только в аналитических контекстах)"),
                        ],
                        db_index=True,
                        max_length=16,
                        verbose_name="Сила срабатывания",
                    ),
                ),
                ("is_active", models.BooleanField(db_index=True, default=True, verbose_name="Активно")),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="classifier_keywords",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Добавил",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Добавлено")),
            ],
            options={
                "verbose_name": "Ключевое слово классификатора",
                "verbose_name_plural": "Ключевые слова классификатора",
                "ordering": ["strength", "keyword"],
            },
        ),
    ]
