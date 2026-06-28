"""
Management-команда: проиндексировать товары в ProductEmbedding.

Идемпотентна: пересоздаёт эмбеддинг только для товаров, у которых
``text_snapshot`` изменился или запись отсутствует.

Использование:
    python manage.py build_embeddings           # все товары
    python manage.py build_embeddings --force   # пересоздать все, даже актуальные
    python manage.py build_embeddings --limit N # только N товаров (dev/test)
"""

from __future__ import annotations

import logging

from django.core.management.base import BaseCommand, CommandError

from ai_assistant.models import ProductEmbedding
from ai_assistant.providers.embeddings import get_embedding_provider
from electronics_network.config import app_settings

_logger = logging.getLogger(__name__)

_BATCH = 32


def _product_text(product) -> str:
    """Собрать текст для эмбеддинга из полей товара."""
    parts = [product.name]
    if product.brand:
        parts.append(product.brand)
    if product.model:
        parts.append(product.model)
    if product.category_id:
        try:
            parts.append(product.category.name)
        except Exception:
            pass
    if product.description:
        parts.append(product.description[:500])
    return " | ".join(p for p in parts if p)


class Command(BaseCommand):
    help = "Создать/обновить ProductEmbedding для всех товаров."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            default=False,
            help="Пересоздать все эмбеддинги, даже актуальные.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Обработать только N товаров (0 = все).",
        )

    def handle(self, *args, **options) -> None:
        from network.models import Product

        force: bool = options["force"]
        limit: int = options["limit"]

        qs = Product.objects.select_related("category").order_by("pk")
        if limit > 0:
            qs = qs[:limit]

        products = list(qs)
        total = len(products)
        self.stdout.write(f"Найдено товаров: {total}")

        try:
            provider = get_embedding_provider()
        except Exception as exc:
            raise CommandError(f"Не удалось создать embedding-провайдер: {exc}") from exc

        batch_size: int = app_settings.rag_embed_batch_size or _BATCH
        updated = skipped = errors = 0

        for start in range(0, total, batch_size):
            batch = products[start : start + batch_size]
            texts = [_product_text(p) for p in batch]

            if not force:
                to_embed: list[tuple] = []
                for p, text in zip(batch, texts):
                    existing = ProductEmbedding.objects.filter(product=p).first()
                    if existing and existing.text_snapshot == text:
                        skipped += 1
                        continue
                    to_embed.append((p, text))
            else:
                to_embed = list(zip(batch, texts))

            if not to_embed:
                continue

            try:
                embed_texts = [t for _, t in to_embed]
                resp = provider.embed(embed_texts)
                for (p, text), vec in zip(to_embed, resp.vectors):
                    ProductEmbedding.objects.update_or_create(
                        product=p,
                        defaults={"embedding": vec, "text_snapshot": text},
                    )
                    updated += 1
            except Exception as exc:
                _logger.exception("Batch embedding failed at offset %d", start)
                errors += len(to_embed)
                self.stderr.write(f"  Ошибка батча {start}–{start + len(to_embed)}: {exc}")

        self.stdout.write(
            self.style.SUCCESS(
                f"Готово: обновлено={updated}, пропущено={skipped}, ошибок={errors}"
            )
        )
