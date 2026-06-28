"""
Тесты management-команды migrate_embedding_dim.

Все деструктивные операции (DELETE, ALTER TABLE, call_command) замокированы —
реальные сетевые вызовы и изменения схемы БД не выполняются.
"""

from __future__ import annotations

from io import StringIO
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_CMD = "ai_assistant.management.commands.migrate_embedding_dim"


def _run_command(*args, **kwargs) -> tuple[str, str]:
    """Вызывает migrate_embedding_dim и возвращает (stdout, stderr)."""
    out = StringIO()
    err = StringIO()
    call_command("migrate_embedding_dim", *args, stdout=out, stderr=err, **kwargs)
    return out.getvalue(), err.getvalue()


def _patch_env(environment: str = "dev", embedding_dim: int = 1536):
    """Патчит app_settings.environment и embedding_dim."""
    from electronics_network.config import app_settings
    return patch.multiple(
        app_settings,
        environment=environment,
        embedding_dim=embedding_dim,
        embedding_provider="auto",
    )


def _noop_alter(self, dim: int) -> None:
    pass


def _noop_delete(self) -> tuple[int, int]:
    return (3, 5)


def _noop_reindex(self) -> None:
    pass


def _noop_rebuild(self) -> None:
    pass


def _patch_all_ops():
    """Заглушает все деструктивные операции команды одним блоком."""
    return (
        patch(f"{_CMD}.Command._delete_stale_rows", _noop_delete),
        patch(f"{_CMD}.Command._alter_vector_columns", _noop_alter),
        patch(f"{_CMD}.Command._reindex_knowledge_documents", _noop_reindex),
        patch(f"{_CMD}.Command._rebuild_product_embeddings", _noop_rebuild),
    )


# ---------------------------------------------------------------------------
# Production safety gate
# ---------------------------------------------------------------------------


class TestProductionSafetyGate:
    """Команда должна отказывать в prod без --confirm."""

    def test_production_without_confirm_raises_command_error(self):
        delete_m = MagicMock(return_value=(0, 0))
        alter_m = MagicMock()
        reindex_m = MagicMock()
        rebuild_m = MagicMock()
        with (
            _patch_env(environment="prod"),
            patch(f"{_CMD}.Command._delete_stale_rows", delete_m),
            patch(f"{_CMD}.Command._alter_vector_columns", alter_m),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", reindex_m),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", rebuild_m),
        ):
            with pytest.raises(CommandError, match="--confirm"):
                _run_command("--dim", "256")

    def test_production_with_confirm_succeeds(self):
        with (
            _patch_env(environment="prod"),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            out, _ = _run_command("--dim", "256", "--confirm")
        assert "256" in out

    def test_dev_without_confirm_succeeds(self):
        with (
            _patch_env(environment="dev"),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            out, _ = _run_command("--dim", "256")
        assert "256" in out

    def test_preprod_without_confirm_succeeds(self):
        with (
            _patch_env(environment="preprod"),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            out, _ = _run_command("--dim", "1024")
        assert "1024" in out

    def test_error_message_mentions_confirm_flag(self):
        with (
            _patch_env(environment="prod"),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            with pytest.raises(CommandError) as exc_info:
                _run_command("--dim", "1536")
        msg = str(exc_info.value)
        assert "--confirm" in msg


# ---------------------------------------------------------------------------
# --skip-reindex flag
# ---------------------------------------------------------------------------


class TestSkipReindexFlag:
    """С флагом --skip-reindex переиндексация должна пропускаться."""

    def test_skip_reindex_skips_reindexing_step(self):
        reindex_m = MagicMock()
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", reindex_m),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            _run_command("--dim", "256", "--skip-reindex")
        reindex_m.assert_not_called()

    def test_skip_reindex_skips_product_embeddings_rebuild(self):
        rebuild_m = MagicMock()
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", rebuild_m),
        ):
            _run_command("--dim", "256", "--skip-reindex")
        rebuild_m.assert_not_called()

    def test_skip_reindex_still_runs_delete_and_alter(self):
        delete_m = MagicMock(return_value=(2, 3))
        alter_m = MagicMock()
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", delete_m),
            patch(f"{_CMD}.Command._alter_vector_columns", alter_m),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            _run_command("--dim", "256", "--skip-reindex")
        delete_m.assert_called_once()
        alter_m.assert_called_once()

    def test_skip_reindex_mentions_manual_instruction_in_output(self):
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            out, _ = _run_command("--dim", "256", "--skip-reindex")
        lower = out.lower()
        assert "skip" in lower or "пропущ" in lower or "вручну" in lower

    def test_without_skip_reindex_runs_both_reindex_and_rebuild(self):
        reindex_m = MagicMock()
        rebuild_m = MagicMock()
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", reindex_m),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", rebuild_m),
        ):
            _run_command("--dim", "256")
        reindex_m.assert_called_once()
        rebuild_m.assert_called_once()


# ---------------------------------------------------------------------------
# Stale row deletion
# ---------------------------------------------------------------------------


class TestStaleRowDeletion:
    """_delete_stale_rows должен удалять KnowledgeChunk и ProductEmbedding."""

    @pytest.mark.django_db
    def test_delete_stale_rows_deletes_knowledge_chunks(self):
        from django.contrib.auth import get_user_model

        from ai_assistant.models import KnowledgeChunk, KnowledgeDocument

        User = get_user_model()
        user = User.objects.create_user(username="tester_del_chunks", password="pw")

        doc = KnowledgeDocument.objects.create(
            title="Test Doc",
            uploaded_by=user,
            status=KnowledgeDocument.Status.INDEXED,
            chunks_count=1,
        )
        chunk = KnowledgeChunk.objects.create(
            document=doc,
            chunk_index=0,
            text="test content",
            embedding=[0.0] * 1536,
        )

        from ai_assistant.management.commands.migrate_embedding_dim import Command

        cmd = Command()
        cmd.stdout = StringIO()
        deleted_chunks, _ = cmd._delete_stale_rows()

        assert deleted_chunks >= 1
        assert not KnowledgeChunk.objects.filter(pk=chunk.pk).exists()

    @pytest.mark.django_db
    def test_delete_stale_rows_resets_indexed_docs_to_pending(self):
        from django.contrib.auth import get_user_model

        from ai_assistant.models import KnowledgeDocument

        User = get_user_model()
        user = User.objects.create_user(username="tester_reset_docs", password="pw")

        doc = KnowledgeDocument.objects.create(
            title="Indexed Doc",
            uploaded_by=user,
            status=KnowledgeDocument.Status.INDEXED,
            chunks_count=5,
        )

        from ai_assistant.management.commands.migrate_embedding_dim import Command

        cmd = Command()
        cmd.stdout = StringIO()
        cmd._delete_stale_rows()

        doc.refresh_from_db()
        assert doc.status == KnowledgeDocument.Status.PENDING
        assert doc.chunks_count == 0

    @pytest.mark.django_db
    def test_delete_stale_rows_returns_integer_counts(self):
        from ai_assistant.management.commands.migrate_embedding_dim import Command

        cmd = Command()
        cmd.stdout = StringIO()
        deleted_chunks, deleted_embeddings = cmd._delete_stale_rows()

        assert isinstance(deleted_chunks, int)
        assert isinstance(deleted_embeddings, int)

    def test_delete_counts_are_printed_to_stdout(self):
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(7, 4))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            out, _ = _run_command("--dim", "256")
        assert "7" in out
        assert "4" in out


# ---------------------------------------------------------------------------
# Re-indexing call is triggered
# ---------------------------------------------------------------------------


class TestReindexingTriggered:
    """После ALTER TABLE команда должна запускать переиндексацию."""

    def test_reindex_knowledge_documents_is_called(self):
        reindex_m = MagicMock()
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", reindex_m),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            _run_command("--dim", "256")
        reindex_m.assert_called_once()

    def test_rebuild_product_embeddings_is_called(self):
        rebuild_m = MagicMock()
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", rebuild_m),
        ):
            _run_command("--dim", "256")
        rebuild_m.assert_called_once()

    def test_alter_vector_columns_called_with_correct_dim(self):
        alter_m = MagicMock()
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", alter_m),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            _run_command("--dim", "512")
        alter_m.assert_called_once_with(512)

    def test_reindex_knowledge_documents_calls_index_document_per_doc(self):
        """_reindex_knowledge_documents вызывает index_document для каждого документа."""
        from ai_assistant.management.commands.migrate_embedding_dim import Command

        cmd = Command()
        cmd.stdout = StringIO()
        cmd.stderr = StringIO()
        cmd.style = MagicMock()
        cmd.style.ERROR = lambda x: x

        mock_doc1 = MagicMock()
        mock_doc1.pk = 1
        mock_doc1.title = "Doc 1"

        mock_doc2 = MagicMock()
        mock_doc2.pk = 2
        mock_doc2.title = "Doc 2"

        mock_qs = MagicMock()
        mock_qs.count.return_value = 2
        mock_qs.__iter__ = MagicMock(return_value=iter([mock_doc1, mock_doc2]))

        with (
            patch("ai_assistant.models.KnowledgeDocument") as MockDoc,
            patch("ai_assistant.rag.indexer.index_document", return_value=3) as mock_index,
        ):
            MockDoc.objects.exclude.return_value.order_by.return_value = mock_qs
            MockDoc.Status = MagicMock()
            cmd._reindex_knowledge_documents()

        assert mock_index.call_count == 2

    def test_reindex_logs_failed_documents_to_stderr(self):
        """IndexingError для одного документа не останавливает обработку остальных."""
        from ai_assistant.management.commands.migrate_embedding_dim import Command
        from ai_assistant.rag.indexer import IndexingError

        cmd = Command()
        cmd.stdout = StringIO()
        err_buf = StringIO()
        cmd.stderr = err_buf
        cmd.style = MagicMock()
        cmd.style.ERROR = lambda x: x

        mock_doc = MagicMock()
        mock_doc.pk = 99
        mock_doc.title = "Bad Doc"

        mock_qs = MagicMock()
        mock_qs.count.return_value = 1
        mock_qs.__iter__ = MagicMock(return_value=iter([mock_doc]))

        with (
            patch("ai_assistant.models.KnowledgeDocument") as MockDoc,
            patch(
                "ai_assistant.rag.indexer.index_document",
                side_effect=IndexingError("embed fail"),
            ),
        ):
            MockDoc.objects.exclude.return_value.order_by.return_value = mock_qs
            MockDoc.Status = MagicMock()
            cmd._reindex_knowledge_documents()

        combined = err_buf.getvalue() + cmd.stdout.getvalue()
        assert "99" in combined or "Bad Doc" in combined

    def test_rebuild_product_embeddings_calls_build_embeddings_command(self):
        """_rebuild_product_embeddings вызывает call_command('build_embeddings', force=True)."""
        from ai_assistant.management.commands.migrate_embedding_dim import Command

        cmd = Command()
        cmd.stdout = StringIO()
        cmd.stderr = StringIO()
        cmd.style = MagicMock()

        with patch(f"{_CMD}.call_command") as mock_cc:
            cmd._rebuild_product_embeddings()

        mock_cc.assert_called_once_with(
            "build_embeddings",
            force=True,
            stdout=cmd.stdout,
            stderr=cmd.stderr,
        )


# ---------------------------------------------------------------------------
# Invalid dim warning
# ---------------------------------------------------------------------------


class TestInvalidDimWarning:
    """Нестандартная размерность должна выводить предупреждение, но не останавливать команду."""

    def test_non_standard_dim_emits_warning_in_output(self):
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            out, _ = _run_command("--dim", "999")
        lower = out.lower()
        assert (
            "нестандарт" in lower
            or "warning" in lower
            or "предупреждени" in lower
            or "999" in lower
        )

    def test_non_standard_dim_does_not_raise_error(self):
        with (
            _patch_env(),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            _run_command("--dim", "128")

    def test_standard_dim_256_no_extra_warning_about_nonstandard(self):
        with (
            _patch_env(embedding_dim=256),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            out, _ = _run_command("--dim", "256")
        assert "нестандарт" not in out.lower()

    def test_standard_dim_1536_no_extra_warning_about_nonstandard(self):
        with (
            _patch_env(embedding_dim=1536),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            out, _ = _run_command("--dim", "1536")
        assert "нестандарт" not in out.lower()

    def test_same_dim_as_current_emits_info_message(self):
        """Если новый dim совпадает с EMBEDDING_DIM — предупреждение что dim не изменился."""
        with (
            _patch_env(embedding_dim=1024),
            patch(f"{_CMD}.Command._delete_stale_rows", MagicMock(return_value=(0, 0))),
            patch(f"{_CMD}.Command._alter_vector_columns", MagicMock()),
            patch(f"{_CMD}.Command._reindex_knowledge_documents", MagicMock()),
            patch(f"{_CMD}.Command._rebuild_product_embeddings", MagicMock()),
        ):
            out, _ = _run_command("--dim", "1024")
        lower = out.lower()
        assert "уже" in lower or "already" in lower or "build_embeddings" in lower

    def test_dim_argument_is_required(self):
        """Без --dim команда должна падать с ошибкой."""
        with pytest.raises((SystemExit, CommandError)):
            _run_command()
