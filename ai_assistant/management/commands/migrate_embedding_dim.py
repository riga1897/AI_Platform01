"""
Management-команда: сменить размерность pgvector-колонок и переиндексировать данные.

Используется при переходе между провайдерами эмбеддингов с разной размерностью:
  openai          → 1536 (text-embedding-3-small)
  yandexgpt       → 256  (Yandex textEmbedding API)
  gigachat        → 1024 (GigaChat Embeddings API)

Шаги выполнения:
  1. Удаляет все строки KnowledgeChunk и ProductEmbedding (старые векторы невалидны).
  2. Меняет тип pgvector-колонок в БД через сырой SQL (ALTER COLUMN TYPE vector(N)).
  3. Переиндексирует все KnowledgeDocument (index_document).
  4. Пересоздаёт ProductEmbedding для всех товаров (build_embeddings --force).

Использование:
    # dev / preprod
    python manage.py migrate_embedding_dim --dim 256

    # prod — обязателен флаг --confirm
    python manage.py migrate_embedding_dim --dim 256 --confirm

Безопасность:
    В production (ENVIRONMENT=prod) команда отказывается работать без --confirm.
"""

from __future__ import annotations

import logging

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from electronics_network.config import app_settings

_logger = logging.getLogger(__name__)

_TABLES = {
    "KnowledgeChunk": "ai_assistant_knowledgechunk",
    "ProductEmbedding": "ai_assistant_productembedding",
}

_VALID_DIMS = {256, 512, 768, 1024, 1536, 3072}


class Command(BaseCommand):
    help = (
        "Сменить размерность pgvector-колонок (EMBEDDING_DIM) и переиндексировать данные. "
        "В production требует флага --confirm."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dim",
            type=int,
            required=True,
            help=(
                "Новая размерность эмбеддингов. "
                "Типичные значения: 256 (YandexGPT), 1024 (GigaChat), 1536 (OpenAI)."
            ),
        )
        parser.add_argument(
            "--confirm",
            action="store_true",
            default=False,
            help="Обязателен в production (ENVIRONMENT=prod). Подтверждает деструктивную операцию.",
        )
        parser.add_argument(
            "--skip-reindex",
            action="store_true",
            default=False,
            help="Пропустить шаг переиндексации (только ALTER + удаление строк).",
        )

    def handle(self, *args, **options) -> None:
        dim: int = options["dim"]
        confirm: bool = options["confirm"]
        skip_reindex: bool = options["skip_reindex"]

        self._safety_check(dim, confirm)

        self.stdout.write(self.style.WARNING(
            f"\n=== migrate_embedding_dim → {dim} ===\n"
            "Шаг 1/3: удаление устаревших векторов..."
        ))
        deleted_chunks, deleted_embeddings = self._delete_stale_rows()
        self.stdout.write(f"  Удалено KnowledgeChunk: {deleted_chunks}")
        self.stdout.write(f"  Удалено ProductEmbedding: {deleted_embeddings}")

        self.stdout.write(self.style.WARNING("Шаг 2/3: ALTER TABLE — смена типа колонок..."))
        self._alter_vector_columns(dim)
        self.stdout.write(f"  Колонки обновлены до vector({dim})")

        if skip_reindex:
            self.stdout.write(self.style.WARNING(
                "--skip-reindex: переиндексация пропущена. "
                "Запустите вручную: build_embeddings --force && ingest_document ..."
            ))
            self.stdout.write(self.style.SUCCESS("\n=== Готово (без переиндексации) ==="))
            return

        self.stdout.write(self.style.WARNING("Шаг 3/3: переиндексация..."))
        self._reindex_knowledge_documents()
        self._rebuild_product_embeddings()

        self.stdout.write(self.style.SUCCESS(
            f"\n=== migrate_embedding_dim → {dim} завершён успешно ==="
        ))

    def _safety_check(self, dim: int, confirm: bool) -> None:
        """Отказать без --confirm в production; предупредить о нестандартной размерности."""
        is_production = app_settings.environment == "prod"
        if is_production and not confirm:
            raise CommandError(
                "В production (ENVIRONMENT=prod) обязателен флаг --confirm.\n"
                "Команда удалит ВСЕ векторы и переиндексирует данные. "
                "Добавьте --confirm, если уверены."
            )

        if dim not in _VALID_DIMS:
            self.stdout.write(self.style.WARNING(
                f"Предупреждение: размерность {dim} нестандартна "
                f"(ожидается одно из {sorted(_VALID_DIMS)}). "
                "Убедитесь, что провайдер поддерживает такую размерность."
            ))

        self.stdout.write(
            f"  Среда: {app_settings.environment} | "
            f"Провайдер: {app_settings.embedding_provider} | "
            f"Текущий EMBEDDING_DIM: {app_settings.embedding_dim} | "
            f"Новый dim: {dim}"
        )
        if app_settings.embedding_dim == dim:
            self.stdout.write(self.style.WARNING(
                f"EMBEDDING_DIM уже равен {dim}. "
                "Если хотите переиндексировать без смены размерности, "
                "используйте build_embeddings --force."
            ))

    def _delete_stale_rows(self) -> tuple[int, int]:
        """Удалить все KnowledgeChunk и ProductEmbedding (векторы невалидны после смены dim)."""
        from ai_assistant.models import KnowledgeChunk, KnowledgeDocument, ProductEmbedding

        deleted_chunks, _ = KnowledgeChunk.objects.all().delete()
        KnowledgeDocument.objects.filter(
            status=KnowledgeDocument.Status.INDEXED
        ).update(status=KnowledgeDocument.Status.PENDING, chunks_count=0)
        deleted_embeddings, _ = ProductEmbedding.objects.all().delete()
        return deleted_chunks, deleted_embeddings

    def _alter_vector_columns(self, dim: int) -> None:
        """
        Изменить тип pgvector-колонок через сырой SQL.

        Выполняется после удаления строк, поэтому USING-приведение не нужно —
        таблицы пусты и ALTER завершается мгновенно.
        """
        with connection.cursor() as cursor:
            for model_name, table in _TABLES.items():
                sql = (
                    f"ALTER TABLE {table} "
                    f"ALTER COLUMN embedding TYPE vector({dim});"
                )
                _logger.info("Executing: %s", sql)
                try:
                    cursor.execute(sql)
                    self.stdout.write(f"  ✓ {model_name} ({table}) → vector({dim})")
                except Exception as exc:
                    raise CommandError(
                        f"Не удалось изменить колонку в {table}: {exc}\n"
                        "Убедитесь, что расширение pgvector установлено "
                        "и версия ≥ 0.5.0."
                    ) from exc

    def _reindex_knowledge_documents(self) -> None:
        """Переиндексировать все KnowledgeDocument (воссоздать KnowledgeChunk)."""
        from ai_assistant.models import KnowledgeDocument
        from ai_assistant.rag.indexer import IndexingError, index_document

        docs = KnowledgeDocument.objects.exclude(
            status=KnowledgeDocument.Status.FAILED
        ).order_by("pk")
        total = docs.count()
        self.stdout.write(f"  Документов для переиндексации: {total}")

        success = 0
        failed = 0
        for doc in docs:
            try:
                count = index_document(doc)
                self.stdout.write(f"  [OK] doc={doc.pk} «{doc.title}» → {count} чанков")
                success += 1
            except IndexingError as exc:
                self.stderr.write(
                    self.style.ERROR(f"  [FAIL] doc={doc.pk} «{doc.title}»: {exc}")
                )
                failed += 1

        self.stdout.write(
            f"  Переиндексация документов: успешно={success}, ошибок={failed}"
        )

    def _rebuild_product_embeddings(self) -> None:
        """Пересоздать ProductEmbedding для всех товаров."""
        self.stdout.write("  Запуск build_embeddings --force ...")
        try:
            call_command("build_embeddings", force=True, stdout=self.stdout, stderr=self.stderr)
        except Exception as exc:
            self.stderr.write(
                self.style.ERROR(f"  build_embeddings завершился с ошибкой: {exc}")
            )
            _logger.exception("build_embeddings failed during migrate_embedding_dim")
