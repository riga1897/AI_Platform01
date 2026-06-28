"""
Тесты для Django system checks модуля ai_assistant.checks.

Проверяем, что:
- W001 появляется при несоответствии EMBEDDING_DIM и фактической размерности в БД
- W002 появляется при несоответствии EMBEDDING_DIM и нативной размерности провайдера
- Оба checks молчат при совпадении размерностей
- Оба checks молчат для провайдера «fake»
- check_embedding_dim_vs_db молчит для SQLite и при db_dim=None
- check_embedding_dim_vs_provider молчит для провайдеров без известной размерности
- ID предупреждений соответствуют константам модуля
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from ai_assistant.checks import (
    EMBEDDING_DIM_DB_MISMATCH_ID,
    EMBEDDING_DIM_PROVIDER_MISMATCH_ID,
    check_embedding_dim_vs_db,
    check_embedding_dim_vs_provider,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_db_check():
    return check_embedding_dim_vs_db(app_configs=None)


def _run_provider_check():
    return check_embedding_dim_vs_provider(app_configs=None)


def _patch_provider_and_dim(effective_provider: str, configured_dim: int):
    """Патчит _get_effective_provider и _get_configured_dim в модуле checks."""
    return (
        patch("ai_assistant.checks._get_effective_provider", return_value=effective_provider),
        patch("ai_assistant.checks._get_configured_dim", return_value=configured_dim),
    )


# ---------------------------------------------------------------------------
# check_embedding_dim_vs_db
# ---------------------------------------------------------------------------


class TestCheckEmbeddingDimVsDb:
    """Тесты W001: несоответствие EMBEDDING_DIM и фактической размерности в БД."""

    def test_returns_warning_on_mismatch(self):
        """При несовпадении размерностей возвращается одно предупреждение W001."""
        mock_conn = MagicMock()
        mock_conn.settings_dict = {"ENGINE": "django.db.backends.postgresql"}

        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="openai"),
            patch("ai_assistant.checks._get_configured_dim", return_value=1536),
            patch("ai_assistant.checks.connection", mock_conn),
            patch("ai_assistant.apps._query_embedding_column_dim", return_value=256),
        ):
            warnings = _run_db_check()

        assert len(warnings) == 1
        w = warnings[0]
        assert w.id == EMBEDDING_DIM_DB_MISMATCH_ID
        assert "1536" in w.msg
        assert "256" in w.msg
        assert "migrate_embedding_dim" in (w.hint or "")

    def test_no_warnings_when_dims_match(self):
        """При совпадении размерностей список пуст."""
        mock_conn = MagicMock()
        mock_conn.settings_dict = {"ENGINE": "django.db.backends.postgresql"}

        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="yandexgpt"),
            patch("ai_assistant.checks._get_configured_dim", return_value=256),
            patch("ai_assistant.checks.connection", mock_conn),
            patch("ai_assistant.apps._query_embedding_column_dim", return_value=256),
        ):
            warnings = _run_db_check()

        assert warnings == []

    def test_skipped_for_fake_provider(self):
        """При embedding_provider=«fake» проверка пропускается."""
        with patch("ai_assistant.checks._get_effective_provider", return_value="fake"):
            warnings = _run_db_check()

        assert warnings == []

    def test_skipped_for_sqlite(self):
        """При SQLite-бэкенде проверка пропускается."""
        mock_conn = MagicMock()
        mock_conn.settings_dict = {"ENGINE": "django.db.backends.sqlite3"}

        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="openai"),
            patch("ai_assistant.checks.connection", mock_conn),
        ):
            warnings = _run_db_check()

        assert warnings == []

    def test_skipped_when_db_dim_is_none(self):
        """Если db_dim=None (таблица не создана), проверка пропускается."""
        mock_conn = MagicMock()
        mock_conn.settings_dict = {"ENGINE": "django.db.backends.postgresql"}

        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="openai"),
            patch("ai_assistant.checks.connection", mock_conn),
            patch("ai_assistant.apps._query_embedding_column_dim", return_value=None),
        ):
            warnings = _run_db_check()

        assert warnings == []

    def test_skipped_on_exception(self):
        """Если возникает неожиданное исключение, check не падает — возвращает []."""
        with patch(
            "ai_assistant.checks._get_effective_provider",
            side_effect=RuntimeError("settings unavailable"),
        ):
            warnings = _run_db_check()

        assert warnings == []

    def test_warning_contains_migrate_command_hint(self):
        """Предупреждение должно содержать подсказку с командой миграции."""
        mock_conn = MagicMock()
        mock_conn.settings_dict = {"ENGINE": "django.db.backends.postgresql"}

        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="openai"),
            patch("ai_assistant.checks._get_configured_dim", return_value=1536),
            patch("ai_assistant.checks.connection", mock_conn),
            patch("ai_assistant.apps._query_embedding_column_dim", return_value=1024),
        ):
            warnings = _run_db_check()

        assert len(warnings) == 1
        assert warnings[0].hint is not None
        assert "migrate_embedding_dim" in warnings[0].hint


# ---------------------------------------------------------------------------
# check_embedding_dim_vs_provider
# ---------------------------------------------------------------------------


class TestCheckEmbeddingDimVsProvider:
    """Тесты W002: несоответствие EMBEDDING_DIM и нативной размерности провайдера."""

    def test_yandexgpt_wrong_dim_returns_warning(self):
        """YandexGPT с EMBEDDING_DIM != 256 возвращает W002."""
        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="yandexgpt"),
            patch("ai_assistant.checks._get_configured_dim", return_value=1536),
        ):
            warnings = _run_provider_check()

        assert len(warnings) == 1
        w = warnings[0]
        assert w.id == EMBEDDING_DIM_PROVIDER_MISMATCH_ID
        assert "yandexgpt" in w.msg
        assert "256" in w.msg
        assert "1536" in w.msg
        assert "migrate_embedding_dim" in (w.hint or "")

    def test_gigachat_wrong_dim_returns_warning(self):
        """GigaChat с EMBEDDING_DIM != 1024 возвращает W002."""
        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="gigachat"),
            patch("ai_assistant.checks._get_configured_dim", return_value=256),
        ):
            warnings = _run_provider_check()

        assert len(warnings) == 1
        w = warnings[0]
        assert w.id == EMBEDDING_DIM_PROVIDER_MISMATCH_ID
        assert "gigachat" in w.msg
        assert "1024" in w.msg

    def test_yandexgpt_correct_dim_no_warning(self):
        """YandexGPT с EMBEDDING_DIM=256 — нет предупреждений."""
        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="yandexgpt"),
            patch("ai_assistant.checks._get_configured_dim", return_value=256),
        ):
            warnings = _run_provider_check()

        assert warnings == []

    def test_gigachat_correct_dim_no_warning(self):
        """GigaChat с EMBEDDING_DIM=1024 — нет предупреждений."""
        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="gigachat"),
            patch("ai_assistant.checks._get_configured_dim", return_value=1024),
        ):
            warnings = _run_provider_check()

        assert warnings == []

    def test_openai_skipped_unknown_native_dim(self):
        """OpenAI не имеет фиксированной нативной размерности — проверка пропускается."""
        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="openai"),
            patch("ai_assistant.checks._get_configured_dim", return_value=3072),
        ):
            warnings = _run_provider_check()

        assert warnings == []

    def test_openai_compatible_skipped(self):
        """openai_compatible пропускается (нет фиксированной размерности)."""
        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="openai_compatible"),
            patch("ai_assistant.checks._get_configured_dim", return_value=512),
        ):
            warnings = _run_provider_check()

        assert warnings == []

    def test_skipped_on_exception(self):
        """Если _get_effective_provider бросает исключение, check возвращает []."""
        with patch(
            "ai_assistant.checks._get_effective_provider",
            side_effect=RuntimeError("settings unavailable"),
        ):
            warnings = _run_provider_check()

        assert warnings == []

    def test_warning_contains_migrate_command_hint(self):
        """Предупреждение должно содержать подсказку с командой migrate_embedding_dim."""
        with (
            patch("ai_assistant.checks._get_effective_provider", return_value="yandexgpt"),
            patch("ai_assistant.checks._get_configured_dim", return_value=1536),
        ):
            warnings = _run_provider_check()

        assert len(warnings) == 1
        assert warnings[0].hint is not None
        assert "migrate_embedding_dim" in warnings[0].hint


# ---------------------------------------------------------------------------
# Warning ID constants
# ---------------------------------------------------------------------------


class TestWarningIdConstants:
    """Константы ID предупреждений должны следовать конвенции Django."""

    def test_db_mismatch_id_format(self):
        assert EMBEDDING_DIM_DB_MISMATCH_ID == "ai_assistant.W001"

    def test_provider_mismatch_id_format(self):
        assert EMBEDDING_DIM_PROVIDER_MISMATCH_ID == "ai_assistant.W002"
