"""Тесты для моделей ai_assistant."""

from __future__ import annotations

import pytest
from django.core.files.base import ContentFile

from ai_assistant.models import AIInteraction, KnowledgeChunk, KnowledgeDocument, SystemInstruction

pytestmark = pytest.mark.django_db


class TestAIInteractionModel:
    def test_str_with_user(self, django_user_model):
        user = django_user_model.objects.create_user(
            username="testllmuser",
            email="testllmuser@example.com",
            password="pass",
        )
        interaction = AIInteraction.objects.create(
            provider="openai",
            input_messages=[{"role": "user", "content": "ping"}],
            output="pong",
            user=user,
        )
        assert "openai" in str(interaction)
        assert "testllmuser" in str(interaction)

    def test_str_without_user(self):
        interaction = AIInteraction.objects.create(
            provider="yandexgpt",
            input_messages=[{"role": "user", "content": "test"}],
            output="answer",
        )
        assert "yandexgpt" in str(interaction)
        assert "anonymous" in str(interaction)

    def test_default_fields(self):
        interaction = AIInteraction.objects.create(
            provider="gigachat",
            input_messages=[],
            output="",
        )
        assert interaction.tokens_input == 0
        assert interaction.tokens_output == 0
        assert interaction.latency_ms == 0
        assert interaction.session_id == ""
        assert str(interaction.cost_usd) == "0.000000"

    def test_ordering(self):
        i1 = AIInteraction.objects.create(provider="openai", input_messages=[], output="1")
        i2 = AIInteraction.objects.create(provider="openai", input_messages=[], output="2")
        qs = AIInteraction.objects.all()
        assert qs[0].pk == i2.pk
        assert qs[1].pk == i1.pk

    def test_meta_verbose_names(self):
        assert AIInteraction._meta.verbose_name == "AI-взаимодействие"
        assert AIInteraction._meta.verbose_name_plural == "AI-взаимодействия"


class TestKnowledgeDocumentModel:
    def test_str(self):
        doc = KnowledgeDocument(title="Регламент возвратов", status=KnowledgeDocument.Status.INDEXED)
        assert "Регламент возвратов" in str(doc)
        assert "Проиндексирован" in str(doc)

    def test_str_pending_status(self):
        doc = KnowledgeDocument(title="Тест", status=KnowledgeDocument.Status.PENDING)
        assert "Ожидает индексации" in str(doc)

    def test_str_failed_status(self):
        doc = KnowledgeDocument(title="Ошибка", status=KnowledgeDocument.Status.FAILED)
        assert "Ошибка индексации" in str(doc)

    def test_visibility_choices(self):
        assert KnowledgeDocument.Visibility.PUBLIC == "PUBLIC"
        assert KnowledgeDocument.Visibility.STAFF_ONLY == "STAFF_ONLY"

    def test_format_choices(self):
        assert KnowledgeDocument.Format.TXT == "TXT"
        assert KnowledgeDocument.Format.PDF == "PDF"


class TestKnowledgeChunkModel:
    def test_str(self):
        doc = KnowledgeDocument.objects.create(
            title="Документ A",
            status=KnowledgeDocument.Status.INDEXED,
            format=KnowledgeDocument.Format.TXT,
        )
        doc.file.save("a.txt", ContentFile(b"hello"), save=True)
        chunk = KnowledgeChunk.objects.create(
            document=doc,
            chunk_index=3,
            text="chunk text",
            embedding=[0.0] * 1536,
        )
        assert "Документ A" in str(chunk)
        assert "3" in str(chunk)


class TestSystemInstructionModel:
    def test_str_active(self):
        instr = SystemInstruction(scope="shop", is_active=True, text="Приветствуй клиентов.")
        result = str(instr)
        assert "✓" in result
        assert "shop" in result

    def test_str_inactive(self):
        instr = SystemInstruction(scope="b2b", is_active=False, text="")
        result = str(instr)
        assert "✗" in result
        assert "b2b" in result
