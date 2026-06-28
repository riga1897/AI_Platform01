"""
Unit-тесты для _build_database_url и pytest_configure из корневого conftest.py.

Покрывают:
- _build_database_url: все варианты env-конфигурации (DATABASE_URL,
  DB_* переменные, спецсимволы в пароле, пустой env).
- pytest_configure: happy-path (stale DBs найдены и удалены + SQL-вызовы
  проверены), no-output path, graceful error path (psycopg2 падает → WARNING),
  skip в xdist-воркере, skip при пустом env.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

# Импортируем тестируемые функции напрямую из уже загруженного модуля,
# не полагаясь на sys.modules["conftest"] в каждом тесте.
_conftest = sys.modules["conftest"]
_build_database_url = _conftest._build_database_url
_pytest_configure = _conftest.pytest_configure


# ---------------------------------------------------------------------------
# _build_database_url
# ---------------------------------------------------------------------------


class TestBuildDatabaseUrl:
    """Unit-тесты _build_database_url из корневого conftest.py."""

    def _call(self, env: dict[str, str]) -> str:
        with patch.dict("os.environ", env, clear=True):
            return _build_database_url()

    def test_database_url_takes_priority(self) -> None:
        """DATABASE_URL возвращается без изменений."""
        env = {
            "DATABASE_URL": "postgresql://user:pass@host/mydb",
            "DB_NAME": "other",
        }
        assert self._call(env) == "postgresql://user:pass@host/mydb"

    def test_db_vars_without_password(self) -> None:
        """DB_* переменные без пароля формируют корректный DSN."""
        env = {
            "DB_NAME": "mydb",
            "DB_USER": "myuser",
            "DB_HOST": "localhost",
            "DB_PORT": "5432",
        }
        assert self._call(env) == "postgresql://myuser@localhost:5432/mydb"

    def test_db_vars_with_password(self) -> None:
        """DB_PASSWORD включается в DSN корректно."""
        env = {
            "DB_NAME": "mydb",
            "DB_USER": "myuser",
            "DB_PASSWORD": "s3cr3t",
            "DB_HOST": "db.example.com",
            "DB_PORT": "5432",
        }
        assert self._call(env) == "postgresql://myuser:s3cr3t@db.example.com:5432/mydb"

    def test_db_vars_with_special_chars_in_password(self) -> None:
        """Спецсимволы в пароле URL-кодируются."""
        env = {
            "DB_NAME": "mydb",
            "DB_USER": "myuser",
            "DB_PASSWORD": "p@ss/word!",
            "DB_HOST": "localhost",
            "DB_PORT": "5432",
        }
        result = self._call(env)
        assert "p%40ss%2Fword%21" in result

    def test_empty_env_returns_empty_string(self) -> None:
        """Без DATABASE_URL и DB_* возвращается пустая строка."""
        assert self._call({}) == ""

    def test_explicit_empty_mapping_returns_empty_string(self) -> None:
        """Явный пустой mapping даёт пустую строку (без чтения os.environ)."""
        assert _build_database_url({}) == ""

    def test_db_vars_missing_db_name_returns_empty(self) -> None:
        """Без DB_NAME DSN не строится."""
        assert self._call({"DB_USER": "myuser", "DB_HOST": "localhost"}) == ""

    def test_db_vars_missing_db_user_returns_empty(self) -> None:
        """Без DB_USER DSN не строится."""
        assert self._call({"DB_NAME": "mydb", "DB_HOST": "localhost"}) == ""


# ---------------------------------------------------------------------------
# pytest_configure hook
# ---------------------------------------------------------------------------


class TestPytestConfigureCleanup:
    """Тесты поведения pytest_configure при очистке зависших test-БД."""

    # ------------------------------------------------------------------
    # Skip paths
    # ------------------------------------------------------------------

    def test_skips_in_xdist_worker(self) -> None:
        """Хук ничего не делает внутри xdist-воркера."""
        cfg = SimpleNamespace(workerinput={"workerid": "gw0"})
        with patch("psycopg2.connect") as mock_connect:
            _pytest_configure(cfg)
        mock_connect.assert_not_called()

    def test_skips_when_no_database_url(self, capsys: pytest.CaptureFixture) -> None:
        """Хук пропускает очистку и выводит NOTE при отсутствии DSN."""
        cfg = SimpleNamespace()
        with patch.dict("os.environ", {}, clear=True):
            with patch("psycopg2.connect") as mock_connect:
                _pytest_configure(cfg)
        mock_connect.assert_not_called()
        assert "NOTE" in capsys.readouterr().out

    # ------------------------------------------------------------------
    # Happy path — включая проверку SQL-вызовов
    # ------------------------------------------------------------------

    def _make_mock_conn(self, stale_dbs: list[str]) -> MagicMock:
        """Mock-подключение: 1 курсор на SELECT, по 2 курсора на terminate+DROP."""
        mock_conn = MagicMock()
        cursors: list[MagicMock] = []
        c_sel = MagicMock()
        c_sel.__enter__ = MagicMock(return_value=c_sel)
        c_sel.__exit__ = MagicMock(return_value=False)
        c_sel.fetchall.return_value = [(db,) for db in stale_dbs]
        cursors.append(c_sel)
        for _ in stale_dbs:
            for _i in range(2):
                c = MagicMock()
                c.__enter__ = MagicMock(return_value=c)
                c.__exit__ = MagicMock(return_value=False)
                cursors.append(c)
        mock_conn.cursor.side_effect = cursors
        # После вызовов MagicMock превращает list side_effect в итератор — сохраняем ссылку.
        mock_conn._cursor_chain = cursors
        return mock_conn

    def test_drops_stale_databases(self, capsys: pytest.CaptureFixture) -> None:
        """Хук удаляет найденные зависшие test-БД и сообщает об этом."""
        cfg = SimpleNamespace()
        mock_conn = self._make_mock_conn(
            ["test_heliumdb_gw0", "test_heliumdb_gw3"]
        )
        env = {"DATABASE_URL": "postgresql://u:p@h/heliumdb"}
        with patch.dict("os.environ", env, clear=True):
            with patch("psycopg2.connect", return_value=mock_conn) as mock_connect:
                _pytest_configure(cfg)

        mock_connect.assert_called_once_with("postgresql://u:p@h/postgres")
        mock_conn.close.assert_called_once()
        out = capsys.readouterr().out
        assert "Dropped 2 stale" in out
        assert "test_heliumdb_gw0" in out
        assert "test_heliumdb_gw3" in out

    def test_drops_stale_databases_terminates_connections_first(self) -> None:
        """Перед DROP вызывается pg_terminate_backend для каждой stale-БД."""
        cfg = SimpleNamespace()

        stale = ["test_heliumdb_gw2"]
        mock_conn = self._make_mock_conn(stale)
        env = {"DATABASE_URL": "postgresql://u:p@h/heliumdb"}
        with patch.dict("os.environ", env, clear=True):
            with patch("psycopg2.connect", return_value=mock_conn):
                _pytest_configure(cfg)

        chain = mock_conn._cursor_chain
        terminate_cursors = [chain[1 + 2 * i] for i in range(len(stale))]
        execute_calls: list[str] = []
        for c in terminate_cursors:
            execute_calls.extend(str(x) for x in c.execute.call_args_list)
        assert any("pg_terminate_backend" in c for c in execute_calls)

    def test_no_output_when_no_stale_databases(
        self, capsys: pytest.CaptureFixture
    ) -> None:
        """Хук молчит, если зависших БД нет."""
        cfg = SimpleNamespace()
        mock_conn = self._make_mock_conn([])
        env = {"DATABASE_URL": "postgresql://u:p@h/heliumdb"}
        with patch.dict("os.environ", env, clear=True):
            with patch("psycopg2.connect", return_value=mock_conn):
                _pytest_configure(cfg)

        assert "Dropped" not in capsys.readouterr().out

    def test_uses_test_database_url_for_dbname_when_set(
        self, capsys: pytest.CaptureFixture
    ) -> None:
        """Имя логической БД для шаблонов stale берётся из TEST_DATABASE_URL."""
        cfg = SimpleNamespace()
        mock_conn = self._make_mock_conn(["test_fromtest_gw0"])
        env = {
            "DATABASE_URL": "postgresql://u:p@h/heliumdb",
            "TEST_DATABASE_URL": "postgresql://u:p@h/fromtest",
        }
        with patch.dict("os.environ", env, clear=True):
            with patch("psycopg2.connect", return_value=mock_conn) as mock_connect:
                _pytest_configure(cfg)

        mock_connect.assert_called_once_with("postgresql://u:p@h/postgres")
        out = capsys.readouterr().out
        assert "test_fromtest_gw0" in out

    # ------------------------------------------------------------------
    # Error path
    # ------------------------------------------------------------------

    def test_prints_warning_on_exception(
        self, capsys: pytest.CaptureFixture
    ) -> None:
        """При ошибке подключения хук печатает WARNING и не поднимает исключение."""
        cfg = SimpleNamespace()
        env = {"DATABASE_URL": "postgresql://u:p@h/heliumdb"}
        with patch.dict("os.environ", env, clear=True):
            with patch("psycopg2.connect", side_effect=Exception("connection refused")):
                _pytest_configure(cfg)  # must not raise

        out = capsys.readouterr().out
        assert "WARNING" in out
        assert "connection refused" in out
