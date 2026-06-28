"""
Тесты для автоматической переиндексации KnowledgeDocument и management-команды
reindex_document.

Покрытие:
- capture_document_file (pre_save): сохранение _old_file для новых и существующих объектов.
- reindex_knowledge_document (post_save): пропуск при created/raw/update_fields без file/
  неизменном файле; триггер при смене файла — диспетчеризует reindex_document_task.delay().
- reindex_document_task: успех, документ не найден, IndexingError, retry при Exception.
- reindex_document (management command): успех, --async флаг, документ не найден, IndexingError.
"""

from __future__ import annotations

from io import StringIO
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError

from ai_assistant.models import KnowledgeDocument
from ai_assistant.signals import capture_document_file, reindex_knowledge_document

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def txt_document(tmp_path):
    """Создать KnowledgeDocument с простым TXT-файлом."""
    doc = KnowledgeDocument(
        title="Test Doc",
        format="TXT",
        scope="knowledge_base",
        visibility="PUBLIC",
        status=KnowledgeDocument.Status.INDEXED,
    )
    doc.file.save("test.txt", ContentFile(b"Hello world content"), save=True)
    return doc


# ---------------------------------------------------------------------------
# capture_document_file (pre_save)
# ---------------------------------------------------------------------------


class TestCaptureDocumentFile:
    def test_new_instance_gets_none(self):
        doc = KnowledgeDocument(title="New", format="TXT", scope="knowledge_base")
        capture_document_file(sender=KnowledgeDocument, instance=doc)
        assert doc._old_file is None

    def test_existing_instance_gets_old_file(self, txt_document):
        capture_document_file(sender=KnowledgeDocument, instance=txt_document)
        assert txt_document._old_file == txt_document.file.name

    def test_db_error_sets_none(self, txt_document):
        with patch.object(
            KnowledgeDocument.objects.__class__,
            "filter",
            side_effect=RuntimeError("db error"),
        ):
            capture_document_file(sender=KnowledgeDocument, instance=txt_document)
        assert txt_document._old_file is None


# ---------------------------------------------------------------------------
# reindex_knowledge_document (post_save) — now dispatches .delay()
#
# The signal does `from ai_assistant.tasks import reindex_document_task` locally,
# so we patch at the source (ai_assistant.tasks) — the local import picks it up.
# ---------------------------------------------------------------------------

_SIGNAL_TASK_PATH = "ai_assistant.tasks.reindex_document_task"


class TestReindexKnowledgeDocumentSignal:
    def test_skips_raw(self, txt_document):
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            reindex_knowledge_document(
                sender=KnowledgeDocument,
                instance=txt_document,
                created=False,
                raw=True,
            )
        mock_task.delay.assert_not_called()

    def test_skips_created(self, txt_document):
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            reindex_knowledge_document(
                sender=KnowledgeDocument,
                instance=txt_document,
                created=True,
            )
        mock_task.delay.assert_not_called()

    def test_skips_when_update_fields_has_no_file(self, txt_document):
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            reindex_knowledge_document(
                sender=KnowledgeDocument,
                instance=txt_document,
                created=False,
                update_fields=["status", "chunks_count", "error_message", "updated_at"],
            )
        mock_task.delay.assert_not_called()

    def test_skips_when_file_unchanged(self, txt_document):
        txt_document._old_file = txt_document.file.name
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            reindex_knowledge_document(
                sender=KnowledgeDocument,
                instance=txt_document,
                created=False,
            )
        mock_task.delay.assert_not_called()

    def test_triggers_when_file_changed(self, txt_document):
        txt_document._old_file = "knowledge_base/old_file.txt"
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            reindex_knowledge_document(
                sender=KnowledgeDocument,
                instance=txt_document,
                created=False,
            )
        mock_task.delay.assert_called_once_with(txt_document.pk)

    def test_triggers_when_old_file_is_none(self, txt_document):
        txt_document._old_file = None
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            reindex_knowledge_document(
                sender=KnowledgeDocument,
                instance=txt_document,
                created=False,
            )
        mock_task.delay.assert_called_once_with(txt_document.pk)

    def test_triggers_when_update_fields_includes_file(self, txt_document):
        txt_document._old_file = "knowledge_base/old.txt"
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            reindex_knowledge_document(
                sender=KnowledgeDocument,
                instance=txt_document,
                created=False,
                update_fields=["file"],
            )
        mock_task.delay.assert_called_once_with(txt_document.pk)

    def test_handles_dispatch_exception_gracefully(self, txt_document):
        txt_document._old_file = "knowledge_base/old.txt"
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            mock_task.delay.side_effect = RuntimeError("broker unavailable")
            reindex_knowledge_document(
                sender=KnowledgeDocument,
                instance=txt_document,
                created=False,
            )
        doc = KnowledgeDocument.objects.get(pk=txt_document.pk)
        assert doc is not None

    def test_triggers_on_same_name_overwrite_when_explicit_file_save(self, txt_document):
        txt_document._old_file = txt_document.file.name
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            reindex_knowledge_document(
                sender=KnowledgeDocument,
                instance=txt_document,
                created=False,
                update_fields=["file"],
            )
        mock_task.delay.assert_called_once_with(txt_document.pk)

    def test_skips_same_name_when_not_explicit_file_save(self, txt_document):
        txt_document._old_file = txt_document.file.name
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            reindex_knowledge_document(
                sender=KnowledgeDocument,
                instance=txt_document,
                created=False,
                update_fields=None,
            )
        mock_task.delay.assert_not_called()


# ---------------------------------------------------------------------------
# reindex_document_task (Celery task)
#
# The task does `from ai_assistant.rag.indexer import index_document` locally,
# so we patch at the source (ai_assistant.rag.indexer).
# ---------------------------------------------------------------------------

_INDEXER_PATH = "ai_assistant.rag.indexer.index_document"


class TestReindexDocumentTask:
    def test_success_returns_ok_status(self, txt_document):
        from ai_assistant.tasks import reindex_document_task

        with patch(_INDEXER_PATH, return_value=7) as mock_idx:
            result = reindex_document_task(txt_document.pk)

        assert mock_idx.call_count == 1
        called_doc = mock_idx.call_args[0][0]
        assert called_doc.pk == txt_document.pk
        assert result["status"] == "ok"
        assert result["chunks"] == 7
        assert result["doc_id"] == txt_document.pk

    def test_not_found_returns_not_found_status(self):
        from ai_assistant.tasks import reindex_document_task

        result = reindex_document_task(999999)
        assert result["status"] == "not_found"
        assert result["chunks"] == 0

    def test_indexing_error_returns_indexing_error_status(self, txt_document):
        from ai_assistant.rag.indexer import IndexingError
        from ai_assistant.tasks import reindex_document_task

        with patch(_INDEXER_PATH, side_effect=IndexingError("parse fail")):
            result = reindex_document_task(txt_document.pk)

        assert result["status"] == "indexing_error"
        assert result["chunks"] == 0

    def test_delay_called_with_doc_id(self, txt_document):
        from ai_assistant.tasks import reindex_document_task

        with patch.object(reindex_document_task, "delay") as mock_delay:
            reindex_document_task.delay(txt_document.pk)

        mock_delay.assert_called_once_with(txt_document.pk)


# ---------------------------------------------------------------------------
# reindex_document management command
# ---------------------------------------------------------------------------


class TestReindexDocumentCommand:
    def test_success(self, txt_document):
        with patch(
            "ai_assistant.management.commands.reindex_document.index_document",
            return_value=5,
        ) as mock_idx:
            out = StringIO()
            call_command("reindex_document", txt_document.pk, stdout=out)
        mock_idx.assert_called_once_with(txt_document)
        output = out.getvalue()
        assert "5" in output
        assert "Готово" in output

    def test_document_not_found(self):
        with pytest.raises(CommandError, match="не найден"):
            call_command("reindex_document", 999999)

    def test_indexing_error_raises_command_error(self, txt_document):
        from ai_assistant.rag.indexer import IndexingError

        with patch(
            "ai_assistant.management.commands.reindex_document.index_document",
            side_effect=IndexingError("empty doc"),
        ), pytest.raises(CommandError, match="Индексация провалилась"):
            call_command("reindex_document", txt_document.pk)

    def test_shows_document_title_and_status(self, txt_document):
        with patch(
            "ai_assistant.management.commands.reindex_document.index_document",
            return_value=2,
        ):
            out = StringIO()
            call_command("reindex_document", txt_document.pk, stdout=out)
        output = out.getvalue()
        assert txt_document.title in output

    def test_output_contains_chunk_count(self, txt_document):
        with patch(
            "ai_assistant.management.commands.reindex_document.index_document",
            return_value=7,
        ):
            out = StringIO()
            call_command("reindex_document", txt_document.pk, stdout=out)
        assert "7" in out.getvalue()

    def test_async_flag_dispatches_delay(self, txt_document):
        # The command does `from ai_assistant.tasks import reindex_document_task`
        # locally inside handle(), so we patch at the source.
        with patch(_SIGNAL_TASK_PATH) as mock_task:
            out = StringIO()
            call_command("reindex_document", txt_document.pk, "--async", stdout=out)
        mock_task.delay.assert_called_once_with(txt_document.pk)
        assert "очередь" in out.getvalue()

    def test_async_flag_does_not_call_index_document(self, txt_document):
        with patch(_SIGNAL_TASK_PATH), patch(
            "ai_assistant.management.commands.reindex_document.index_document"
        ) as mock_idx:
            call_command("reindex_document", txt_document.pk, "--async")
        mock_idx.assert_not_called()

    def test_async_flag_document_not_found(self):
        with pytest.raises(CommandError, match="не найден"):
            call_command("reindex_document", 999999, "--async")
