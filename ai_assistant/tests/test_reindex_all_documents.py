"""
Тесты для management-команды reindex_all_documents.

Покрытие:
- Успешная индексация всех PENDING/FAILED документов.
- Частичные ошибки (один из нескольких документов падает).
- Фильтр --status: только указанные статусы обрабатываются.
- Фильтр --scope: только документы с нужным scope.
- Флаг --dry-run: документы не индексируются, вывод информативен.
- Пустой результат (фильтр не совпадает ни с одним документом).
- Неожиданные исключения (не IndexingError) тоже считаются failed.
- Вывод содержит корректный итоговый счётчик indexed/failed/skipped.
"""

from __future__ import annotations

from io import StringIO
from unittest.mock import call, patch

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command

from ai_assistant.models import KnowledgeDocument

pytestmark = pytest.mark.django_db

_INDEXER_PATH = "ai_assistant.management.commands.reindex_all_documents.index_document"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_doc(title: str, status: str, scope: str = "knowledge_base") -> KnowledgeDocument:
    """Создать и сохранить KnowledgeDocument с фиктивным TXT-файлом."""
    doc = KnowledgeDocument(
        title=title,
        format="TXT",
        scope=scope,
        visibility="PUBLIC",
        status=status,
    )
    doc.file.save(f"{title.lower().replace(' ', '_')}.txt", ContentFile(b"test content"), save=True)
    return doc


# ---------------------------------------------------------------------------
# Bulk success
# ---------------------------------------------------------------------------


class TestReindexAllSuccess:
    def test_indexes_pending_and_failed_by_default(self):
        pending = _make_doc("Pending Doc", KnowledgeDocument.Status.PENDING)
        failed = _make_doc("Failed Doc", KnowledgeDocument.Status.FAILED)
        indexed_doc = _make_doc("Indexed Doc", KnowledgeDocument.Status.INDEXED)

        with patch(_INDEXER_PATH, return_value=3) as mock_idx:
            out = StringIO()
            call_command("reindex_all_documents", stdout=out)

        assert mock_idx.call_count == 2
        called_ids = {c.args[0].pk for c in mock_idx.call_args_list}
        assert pending.pk in called_ids
        assert failed.pk in called_ids
        assert indexed_doc.pk not in called_ids

    def test_output_contains_indexed_count(self):
        _make_doc("Doc A", KnowledgeDocument.Status.PENDING)
        _make_doc("Doc B", KnowledgeDocument.Status.FAILED)

        with patch(_INDEXER_PATH, return_value=5):
            out = StringIO()
            call_command("reindex_all_documents", stdout=out)

        output = out.getvalue()
        assert "проиндексировано — 2" in output

    def test_output_shows_zero_failures_on_success(self):
        _make_doc("Doc A", KnowledgeDocument.Status.PENDING)

        with patch(_INDEXER_PATH, return_value=2):
            out = StringIO()
            call_command("reindex_all_documents", stdout=out)

        assert "ошибок — 0" in out.getvalue()

    def test_single_pending_document(self):
        doc = _make_doc("Single Pending", KnowledgeDocument.Status.PENDING)

        with patch(_INDEXER_PATH, return_value=7) as mock_idx:
            out = StringIO()
            call_command("reindex_all_documents", stdout=out)

        mock_idx.assert_called_once_with(doc)
        assert "проиндексировано — 1" in out.getvalue()


# ---------------------------------------------------------------------------
# Partial failures
# ---------------------------------------------------------------------------


class TestReindexAllPartialFailure:
    def test_indexing_error_counted_as_failure(self):
        _make_doc("Good Doc", KnowledgeDocument.Status.PENDING)
        _make_doc("Bad Doc", KnowledgeDocument.Status.FAILED)

        from ai_assistant.rag.indexer import IndexingError

        side_effects = [4, IndexingError("embed failed")]

        with patch(_INDEXER_PATH, side_effect=side_effects):
            out = StringIO()
            err = StringIO()
            call_command("reindex_all_documents", stdout=out, stderr=err)

        output = out.getvalue()
        assert "проиндексировано — 1" in output
        assert "ошибок — 1" in output

    def test_unexpected_exception_counted_as_failure(self):
        _make_doc("Good", KnowledgeDocument.Status.PENDING)
        _make_doc("Crasher", KnowledgeDocument.Status.FAILED)

        side_effects = [3, RuntimeError("unexpected crash")]

        with patch(_INDEXER_PATH, side_effect=side_effects):
            out = StringIO()
            err = StringIO()
            call_command("reindex_all_documents", stdout=out, stderr=err)

        output = out.getvalue()
        assert "проиндексировано — 1" in output
        assert "ошибок — 1" in output

    def test_all_fail(self):
        _make_doc("Fail 1", KnowledgeDocument.Status.PENDING)
        _make_doc("Fail 2", KnowledgeDocument.Status.PENDING)

        from ai_assistant.rag.indexer import IndexingError

        with patch(_INDEXER_PATH, side_effect=IndexingError("oops")):
            out = StringIO()
            err = StringIO()
            call_command("reindex_all_documents", stdout=out, stderr=err)

        assert "проиндексировано — 0" in out.getvalue()
        assert "ошибок — 2" in out.getvalue()

    def test_error_written_to_stderr(self):
        _make_doc("Bad Doc", KnowledgeDocument.Status.PENDING)

        from ai_assistant.rag.indexer import IndexingError

        with patch(_INDEXER_PATH, side_effect=IndexingError("something broke")):
            out = StringIO()
            err = StringIO()
            call_command("reindex_all_documents", stdout=out, stderr=err)

        assert "something broke" in err.getvalue()


# ---------------------------------------------------------------------------
# --status filter
# ---------------------------------------------------------------------------


class TestReindexAllStatusFilter:
    def test_status_pending_only(self):
        pending = _make_doc("Pending", KnowledgeDocument.Status.PENDING)
        failed = _make_doc("Failed", KnowledgeDocument.Status.FAILED)

        with patch(_INDEXER_PATH, return_value=1) as mock_idx:
            call_command("reindex_all_documents", statuses=["PENDING"])

        called_ids = {c.args[0].pk for c in mock_idx.call_args_list}
        assert pending.pk in called_ids
        assert failed.pk not in called_ids

    def test_status_failed_only(self):
        pending = _make_doc("Pending", KnowledgeDocument.Status.PENDING)
        failed = _make_doc("Failed", KnowledgeDocument.Status.FAILED)

        with patch(_INDEXER_PATH, return_value=1) as mock_idx:
            call_command("reindex_all_documents", statuses=["FAILED"])

        called_ids = {c.args[0].pk for c in mock_idx.call_args_list}
        assert failed.pk in called_ids
        assert pending.pk not in called_ids

    def test_status_indexed_triggers_reindex(self):
        doc = _make_doc("Indexed", KnowledgeDocument.Status.INDEXED)

        with patch(_INDEXER_PATH, return_value=2) as mock_idx:
            call_command("reindex_all_documents", statuses=["INDEXED"])

        mock_idx.assert_called_once_with(doc)

    def test_multiple_statuses_via_list(self):
        pending = _make_doc("Pending", KnowledgeDocument.Status.PENDING)
        failed = _make_doc("Failed", KnowledgeDocument.Status.FAILED)
        indexed = _make_doc("Indexed", KnowledgeDocument.Status.INDEXED)

        with patch(_INDEXER_PATH, return_value=1) as mock_idx:
            call_command("reindex_all_documents", statuses=["PENDING", "FAILED"])

        called_ids = {c.args[0].pk for c in mock_idx.call_args_list}
        assert pending.pk in called_ids
        assert failed.pk in called_ids
        assert indexed.pk not in called_ids

    def test_no_matching_status_prints_warning(self):
        _make_doc("Indexed Only", KnowledgeDocument.Status.INDEXED)

        with patch(_INDEXER_PATH) as mock_idx:
            out = StringIO()
            call_command("reindex_all_documents", statuses=["PENDING"], stdout=out)

        mock_idx.assert_not_called()
        assert "не найдено" in out.getvalue()


# ---------------------------------------------------------------------------
# --scope filter
# ---------------------------------------------------------------------------


class TestReindexAllScopeFilter:
    def test_scope_filters_correctly(self):
        kb_doc = _make_doc("KB Doc", KnowledgeDocument.Status.PENDING, scope="knowledge_base")
        shop_doc = _make_doc("Shop Doc", KnowledgeDocument.Status.PENDING, scope="shop")

        with patch(_INDEXER_PATH, return_value=1) as mock_idx:
            call_command("reindex_all_documents", scope="knowledge_base")

        called_ids = {c.args[0].pk for c in mock_idx.call_args_list}
        assert kb_doc.pk in called_ids
        assert shop_doc.pk not in called_ids

    def test_scope_and_status_combined(self):
        target = _make_doc("Target", KnowledgeDocument.Status.FAILED, scope="shop")
        other_scope = _make_doc("Other Scope", KnowledgeDocument.Status.FAILED, scope="b2b")
        other_status = _make_doc("Other Status", KnowledgeDocument.Status.INDEXED, scope="shop")

        with patch(_INDEXER_PATH, return_value=1) as mock_idx:
            call_command("reindex_all_documents", statuses=["FAILED"], scope="shop")

        called_ids = {c.args[0].pk for c in mock_idx.call_args_list}
        assert target.pk in called_ids
        assert other_scope.pk not in called_ids
        assert other_status.pk not in called_ids

    def test_no_matching_scope_prints_warning(self):
        _make_doc("KB Doc", KnowledgeDocument.Status.PENDING, scope="knowledge_base")

        with patch(_INDEXER_PATH) as mock_idx:
            out = StringIO()
            call_command("reindex_all_documents", scope="nonexistent_scope", stdout=out)

        mock_idx.assert_not_called()
        assert "не найдено" in out.getvalue()


# ---------------------------------------------------------------------------
# --dry-run flag
# ---------------------------------------------------------------------------


class TestReindexAllDryRun:
    def test_dry_run_does_not_call_indexer(self):
        _make_doc("Pending Doc", KnowledgeDocument.Status.PENDING)
        _make_doc("Failed Doc", KnowledgeDocument.Status.FAILED)

        with patch(_INDEXER_PATH) as mock_idx:
            call_command("reindex_all_documents", dry_run=True)

        mock_idx.assert_not_called()

    def test_dry_run_output_contains_dry_run_label(self):
        _make_doc("Pending Doc", KnowledgeDocument.Status.PENDING)

        with patch(_INDEXER_PATH):
            out = StringIO()
            call_command("reindex_all_documents", dry_run=True, stdout=out)

        assert "dry-run" in out.getvalue()

    def test_dry_run_lists_matching_documents(self):
        doc = _make_doc("My Doc", KnowledgeDocument.Status.PENDING)

        with patch(_INDEXER_PATH):
            out = StringIO()
            call_command("reindex_all_documents", dry_run=True, stdout=out)

        output = out.getvalue()
        assert "My Doc" in output
        assert str(doc.pk) in output

    def test_dry_run_shows_document_count(self):
        _make_doc("Doc 1", KnowledgeDocument.Status.PENDING)
        _make_doc("Doc 2", KnowledgeDocument.Status.FAILED)

        with patch(_INDEXER_PATH):
            out = StringIO()
            call_command("reindex_all_documents", dry_run=True, stdout=out)

        assert "2" in out.getvalue()

    def test_dry_run_with_scope_filter(self):
        kb_doc = _make_doc("KB Doc", KnowledgeDocument.Status.PENDING, scope="knowledge_base")
        shop_doc = _make_doc("Shop Doc", KnowledgeDocument.Status.PENDING, scope="shop")

        with patch(_INDEXER_PATH):
            out = StringIO()
            call_command("reindex_all_documents", dry_run=True, scope="knowledge_base", stdout=out)

        output = out.getvalue()
        assert "KB Doc" in output
        assert "Shop Doc" not in output

    def test_dry_run_with_no_matching_docs(self):
        _make_doc("Indexed Only", KnowledgeDocument.Status.INDEXED)

        with patch(_INDEXER_PATH):
            out = StringIO()
            call_command("reindex_all_documents", dry_run=True, statuses=["PENDING"], stdout=out)

        output = out.getvalue()
        assert "0" in output


# ---------------------------------------------------------------------------
# CLI argument parser wiring
# ---------------------------------------------------------------------------


class TestReindexAllArgparserWiring:
    def test_status_flag_parsed_from_argv(self):
        """Validate that --status is correctly wired through argparse (not just call_command kwarg)."""
        pending = _make_doc("Pending", KnowledgeDocument.Status.PENDING)
        failed = _make_doc("Failed", KnowledgeDocument.Status.FAILED)

        with patch(_INDEXER_PATH, return_value=1) as mock_idx:
            out = StringIO()
            call_command(
                "reindex_all_documents",
                "--status", "PENDING",
                stdout=out,
            )

        called_ids = {c.args[0].pk for c in mock_idx.call_args_list}
        assert pending.pk in called_ids
        assert failed.pk not in called_ids

    def test_repeated_status_flags_parsed_from_argv(self):
        """--status can be repeated on the CLI to combine multiple statuses."""
        pending = _make_doc("Pending", KnowledgeDocument.Status.PENDING)
        failed = _make_doc("Failed", KnowledgeDocument.Status.FAILED)
        indexed = _make_doc("Indexed", KnowledgeDocument.Status.INDEXED)

        with patch(_INDEXER_PATH, return_value=1) as mock_idx:
            out = StringIO()
            call_command(
                "reindex_all_documents",
                "--status", "PENDING",
                "--status", "FAILED",
                stdout=out,
            )

        called_ids = {c.args[0].pk for c in mock_idx.call_args_list}
        assert pending.pk in called_ids
        assert failed.pk in called_ids
        assert indexed.pk not in called_ids

    def test_dry_run_flag_parsed_from_argv(self):
        """--dry-run passed as a CLI argument prevents indexing."""
        _make_doc("Pending", KnowledgeDocument.Status.PENDING)

        with patch(_INDEXER_PATH) as mock_idx:
            call_command("reindex_all_documents", "--dry-run")

        mock_idx.assert_not_called()

    def test_scope_flag_parsed_from_argv(self):
        """--scope passed as a CLI argument filters correctly."""
        kb_doc = _make_doc("KB", KnowledgeDocument.Status.PENDING, scope="knowledge_base")
        shop_doc = _make_doc("Shop", KnowledgeDocument.Status.PENDING, scope="shop")

        with patch(_INDEXER_PATH, return_value=1) as mock_idx:
            call_command("reindex_all_documents", "--scope", "knowledge_base")

        called_ids = {c.args[0].pk for c in mock_idx.call_args_list}
        assert kb_doc.pk in called_ids
        assert shop_doc.pk not in called_ids


# ---------------------------------------------------------------------------
# Empty / edge cases
# ---------------------------------------------------------------------------


class TestReindexAllEdgeCases:
    def test_no_documents_in_db(self):
        with patch(_INDEXER_PATH) as mock_idx:
            out = StringIO()
            call_command("reindex_all_documents", stdout=out)

        mock_idx.assert_not_called()
        assert "не найдено" in out.getvalue()

    def test_output_contains_skipped_count(self):
        _make_doc("Doc", KnowledgeDocument.Status.PENDING)

        with patch(_INDEXER_PATH, return_value=1):
            out = StringIO()
            call_command("reindex_all_documents", stdout=out)

        assert "пропущено — 0" in out.getvalue()

    def test_output_shows_scope_in_header_when_provided(self):
        _make_doc("Doc", KnowledgeDocument.Status.PENDING, scope="shop")

        with patch(_INDEXER_PATH, return_value=1):
            out = StringIO()
            call_command("reindex_all_documents", scope="shop", stdout=out)

        assert "shop" in out.getvalue()

    def test_indexing_status_documents_are_skipped(self):
        """Documents currently INDEXING are skipped to avoid racing another worker."""
        indexing_doc = _make_doc("In Progress", KnowledgeDocument.Status.INDEXING)

        with patch(_INDEXER_PATH) as mock_idx:
            out = StringIO()
            call_command("reindex_all_documents", statuses=["INDEXING"], stdout=out)

        mock_idx.assert_not_called()
        output = out.getvalue()
        assert "пропущен" in output
        assert str(indexing_doc.pk) in output

    def test_skipped_count_in_summary(self):
        """INDEXING docs increment the skipped counter in the summary line."""
        _make_doc("Pending Doc", KnowledgeDocument.Status.PENDING)
        _make_doc("Indexing Doc", KnowledgeDocument.Status.INDEXING)

        with patch(_INDEXER_PATH, return_value=2):
            out = StringIO()
            call_command(
                "reindex_all_documents",
                statuses=["PENDING", "INDEXING"],
                stdout=out,
            )

        output = out.getvalue()
        assert "проиндексировано — 1" in output
        assert "пропущено — 1" in output
