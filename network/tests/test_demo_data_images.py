"""Тесты, что демо-данные не используют битые URL картинок."""
from __future__ import annotations

from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from network.models import Product


class TestDemoDataImageUrls(TestCase):
    """Демо-загрузчик не должен оставлять битых ссылок на картинки."""

    def test_loader_source_does_not_reference_example_com(self) -> None:
        """В исходнике load_demo_data нет хоста example.com (он был источником 404)."""
        path = Path("network/management/commands/load_demo_data.py")
        source = path.read_text(encoding="utf-8")
        self.assertNotIn(
            "example.com",
            source,
            "Demo data must not reference example.com (those URLs return 404 in browser).",
        )

    def test_loaded_products_have_no_broken_image_urls(self) -> None:
        """После загрузки демо-данных все image_url либо пустые, либо без example.com."""
        out = StringIO()
        call_command("load_demo_data", stdout=out)
        for product in Product.objects.all():
            self.assertNotIn(
                "example.com",
                product.image_url,
                f"Product {product.pk} ({product.name}) has broken image URL: {product.image_url!r}",
            )
