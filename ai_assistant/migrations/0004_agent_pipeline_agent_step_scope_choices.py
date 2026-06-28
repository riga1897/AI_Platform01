import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("ai_assistant", "0003_product_embedding_chat_session_chat_message"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="knowledgedocument",
            name="scope",
            field=models.CharField(
                choices=[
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
                ],
                db_index=True,
                default="knowledge_base",
                max_length=32,
                verbose_name="Сценарий (scope)",
            ),
        ),
        migrations.AlterField(
            model_name="systeminstruction",
            name="scope",
            field=models.CharField(
                choices=[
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
                ],
                db_index=True,
                max_length=32,
                unique=True,
                verbose_name="Scope",
            ),
        ),
        migrations.CreateModel(
            name="AgentPipeline",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("task", models.TextField(verbose_name="Задача пользователя")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PENDING", "Ожидает запуска"),
                            ("AWAITING_REPLY", "Ожидает ответа пользователя"),
                            ("RUNNING", "Выполняется"),
                            ("COMPLETED", "Завершён"),
                            ("FAILED", "Ошибка"),
                        ],
                        db_index=True,
                        default="PENDING",
                        max_length=20,
                        verbose_name="Статус",
                    ),
                ),
                (
                    "plan",
                    models.JSONField(
                        blank=True,
                        default=dict,
                        verbose_name="Состояние оркестратора",
                    ),
                ),
                (
                    "result",
                    models.TextField(blank=True, verbose_name="Финальный результат"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="Создан"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="Обновлён"),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="agent_pipelines",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Создал",
                    ),
                ),
            ],
            options={
                "verbose_name": "Агентный pipeline",
                "verbose_name_plural": "Агентные pipeline'ы",
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="AgentStep",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "agent_name",
                    models.CharField(
                        db_index=True,
                        max_length=64,
                        verbose_name="Имя агента",
                    ),
                ),
                (
                    "input",
                    models.JSONField(
                        blank=True,
                        default=dict,
                        verbose_name="Входной контекст",
                    ),
                ),
                (
                    "output",
                    models.TextField(blank=True, verbose_name="Вывод агента"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PENDING", "Ожидает"),
                            ("RUNNING", "Выполняется"),
                            ("COMPLETED", "Завершён"),
                            ("FAILED", "Ошибка"),
                            ("SKIPPED", "Пропущен"),
                        ],
                        db_index=True,
                        default="PENDING",
                        max_length=20,
                        verbose_name="Статус",
                    ),
                ),
                (
                    "order",
                    models.IntegerField(default=0, verbose_name="Порядковый номер"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="Создан"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="Обновлён"),
                ),
                (
                    "pipeline",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="steps",
                        to="ai_assistant.agentpipeline",
                        verbose_name="Pipeline",
                    ),
                ),
            ],
            options={
                "verbose_name": "Шаг агентного pipeline",
                "verbose_name_plural": "Шаги агентного pipeline",
                "ordering": ["pipeline_id", "order"],
            },
        ),
    ]
