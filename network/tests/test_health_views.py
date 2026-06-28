"""
Tests for healthcheck endpoints: /healthz/, /readyz/, and /worker-healthz/.
"""

import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from django.test import Client, override_settings


@pytest.fixture
def client():
    return Client()


class TestHealthz:
    def test_healthz_returns_200(self, client):
        response = client.get("/healthz/")
        assert response.status_code == 200

    def test_healthz_body(self, client):
        response = client.get("/healthz/")
        data = json.loads(response.content)
        assert data == {"status": "ok"}

    def test_healthz_no_cache(self, client):
        response = client.get("/healthz/")
        assert response["Cache-Control"] == "no-store"

    def test_healthz_no_auth_required(self, client):
        response = client.get("/healthz/")
        assert response.status_code == 200


class TestBrowserCheck:
    def test_check_page_returns_200(self, client):
        with patch("electronics_network.spa_views.app_settings.environment", "dev"):
            response = client.get("/check/")

        assert response.status_code == 200
        assert "Бэкенд Electronics Network" in response.content.decode()
        assert "Локальный frontend (Vite)" in response.content.decode()

    @override_settings(DEBUG=False)
    def test_check_page_uses_dev_text_by_environment_not_debug(self, client):
        with patch("electronics_network.spa_views.app_settings.environment", "dev"):
            response = client.get("/check/")

        body = response.content.decode()
        assert response.status_code == 200
        assert "Локальный frontend (Vite)" in body
        assert "http://localhost:5173/" in body

    @override_settings(DEBUG=True)
    def test_check_page_uses_production_text_in_prod_environment(self, client):
        with patch("electronics_network.spa_views.app_settings.environment", "prod"):
            response = client.get("/check/")

        body = response.content.decode()
        assert response.status_code == 200
        assert "Собранный frontend обслуживается этим же backend" in body
        assert "localhost:5173" not in body

    @override_settings(DEBUG=True)
    def test_check_page_uses_built_frontend_text_in_preprod_environment(self, client):
        with patch("electronics_network.spa_views.app_settings.environment", "preprod"):
            response = client.get("/check/")

        body = response.content.decode()
        assert response.status_code == 200
        assert "Собранный frontend обслуживается этим же backend" in body
        assert "localhost:5173" not in body

    def test_check_page_links_to_backend_entrypoints(self, client):
        response = client.get("/check/")
        body = response.content.decode()
        for path in (
            "/api/v1/",
            "/api/docs/",
            "/api/redoc/",
            "/admin/",
            "/healthz/",
            "/readyz/",
            "/worker-healthz/",
        ):
            assert path in body

    def test_check_without_slash_redirects(self, client):
        response = client.get("/check")
        assert response.status_code == 302
        assert response["Location"] == "/check/"

    def test_favicon_svg_returns_image(self, client):
        response = client.get("/favicon.svg")
        assert response.status_code == 200
        assert response["Content-Type"] == "image/svg+xml"

    def test_favicon_ico_redirects_to_svg(self, client):
        response = client.get("/favicon.ico")
        assert response.status_code == 302
        assert response["Location"] == "/favicon.svg"

    def test_collected_spa_index_uses_static_asset_urls(self):
        index_html = "staticfiles/index.html"
        with open(index_html, encoding="utf-8") as f:
            body = f.read()

        assert "/static/assets/" in body
        assert 'href="/vite.svg"' not in body
        assert 'src="/assets/' not in body
        assert 'href="/assets/' not in body

        match = re.search(r'src="/static/assets/(index-[^"]+\.js)"', body)
        assert match is not None

        main_bundle = Path("staticfiles/assets") / match.group(1)
        bundle_body = main_bundle.read_text(encoding="utf-8")
        assert 'return"/static/"+' in bundle_body
        assert 'return"/"+' not in bundle_body


@pytest.mark.django_db
class TestReadyz:
    def test_readyz_returns_200_when_db_ok(self, client):
        response = client.get("/readyz/")
        assert response.status_code == 200

    def test_readyz_body_when_db_ok(self, client):
        response = client.get("/readyz/")
        data = json.loads(response.content)
        assert data["status"] == "ok"
        assert data["db"] == "ok"
        assert data["migrations"] == "ok"

    def test_readyz_no_cache(self, client):
        response = client.get("/readyz/")
        assert response["Cache-Control"] == "no-store"

    def test_readyz_returns_503_when_db_unavailable(self, client):
        from django.db import OperationalError

        with patch("network.health_views.connection") as mock_conn:
            mock_conn.ensure_connection.side_effect = OperationalError("DB down")
            response = client.get("/readyz/")

        assert response.status_code == 503
        data = json.loads(response.content)
        assert data["status"] == "error"
        assert data["db"] == "error"

    def test_readyz_returns_503_when_pending_migrations(self, client):
        fake_plan = [MagicMock()]

        with patch("network.health_views.MigrationExecutor") as MockExecutor:  # noqa: N806
            instance = MockExecutor.return_value
            instance.loader.graph.leaf_nodes.return_value = []
            instance.migration_plan.return_value = fake_plan
            response = client.get("/readyz/")

        assert response.status_code == 503
        data = json.loads(response.content)
        assert data["status"] == "error"
        assert data["migrations"] == "pending"

    def test_readyz_no_auth_required(self, client):
        response = client.get("/readyz/")
        assert response.status_code == 200

    def test_readyz_returns_503_when_migration_executor_raises(self, client):
        """Покрывает ветку except Exception в миграционной проверке (строки 47-50)."""
        with patch("network.health_views.MigrationExecutor") as MockExecutor:  # noqa: N806
            MockExecutor.side_effect = Exception("unexpected error")
            response = client.get("/readyz/")

        assert response.status_code == 503
        data = json.loads(response.content)
        assert data["status"] == "error"
        assert data["migrations"] == "error"


class TestWorkerHealthz:
    def test_sqla_broker_returns_200_degraded(self, client):
        with patch("network.health_views.settings") as mock_settings:
            mock_settings.CELERY_BROKER_URL = "sqla+postgresql://user:pass@localhost/db"
            response = client.get("/worker-healthz/")

        assert response.status_code == 200
        data = json.loads(response.content)
        assert data["status"] == "degraded"
        assert data["broker_type"] == "sqla"

    def test_sqla_broker_detail_message(self, client):
        with patch("network.health_views.settings") as mock_settings:
            mock_settings.CELERY_BROKER_URL = "sqla+postgresql://localhost/db"
            response = client.get("/worker-healthz/")

        data = json.loads(response.content)
        assert "SQLAlchemy" in data["detail"]
        assert "CELERY_BROKER_URL=redis://" in data["detail"]

    def test_redis_broker_ok_when_ping_succeeds(self, client):
        mock_client = MagicMock()
        mock_client.ping.return_value = True

        with patch("network.health_views.settings") as mock_settings, patch(
            "network.health_views.redis.Redis.from_url", return_value=mock_client
        ):
            mock_settings.CELERY_BROKER_URL = "redis://localhost:6379/0"
            response = client.get("/worker-healthz/")

        assert response.status_code == 200
        data = json.loads(response.content)
        assert data["status"] == "ok"
        assert data["broker_type"] == "redis"

    def test_redis_broker_error_when_ping_fails(self, client):
        with patch("network.health_views.settings") as mock_settings, patch(
            "network.health_views.redis.Redis.from_url",
            side_effect=Exception("Connection refused"),
        ):
            mock_settings.CELERY_BROKER_URL = "redis://localhost:6379/0"
            response = client.get("/worker-healthz/")

        assert response.status_code == 503
        data = json.loads(response.content)
        assert data["status"] == "error"
        assert "Connection refused" in data["detail"]

    def test_unknown_broker_returns_503(self, client):
        with patch("network.health_views.settings") as mock_settings:
            mock_settings.CELERY_BROKER_URL = "amqp://localhost/"
            response = client.get("/worker-healthz/")

        assert response.status_code == 503
        data = json.loads(response.content)
        assert data["status"] == "error"
        assert data["broker_type"] == "unknown"

    def test_empty_broker_url_returns_503(self, client):
        with patch("network.health_views.settings") as mock_settings:
            mock_settings.CELERY_BROKER_URL = ""
            response = client.get("/worker-healthz/")

        assert response.status_code == 503
        data = json.loads(response.content)
        assert data["status"] == "error"

    def test_password_in_redis_url_is_redacted(self, client):
        mock_client = MagicMock()
        mock_client.ping.return_value = True

        with patch("network.health_views.settings") as mock_settings, patch(
            "network.health_views.redis.Redis.from_url", return_value=mock_client
        ):
            mock_settings.CELERY_BROKER_URL = "redis://:secret@localhost:6379/0"
            response = client.get("/worker-healthz/")

        data = json.loads(response.content)
        assert "secret" not in data["broker_url"]
        assert "***" in data["broker_url"]

    def test_no_cache_header(self, client):
        with patch("network.health_views.settings") as mock_settings:
            mock_settings.CELERY_BROKER_URL = "sqla+postgresql://localhost/db"
            response = client.get("/worker-healthz/")

        assert response["Cache-Control"] == "no-store"

    def test_no_auth_required(self, client):
        with patch("network.health_views.settings") as mock_settings:
            mock_settings.CELERY_BROKER_URL = "sqla+postgresql://localhost/db"
            response = client.get("/worker-healthz/")

        assert response.status_code == 200

    def test_memory_broker_returns_200_skipped(self, client):
        with patch("network.health_views.settings") as mock_settings:
            mock_settings.CELERY_BROKER_URL = "memory://"
            response = client.get("/worker-healthz/")

        assert response.status_code == 200
        data = json.loads(response.content)
        assert data["status"] == "skipped"
        assert data["broker_type"] == "memory"

    def test_memory_broker_includes_detail_in_dev(self, client):
        with patch("network.health_views.settings") as mock_settings:
            mock_settings.CELERY_BROKER_URL = "memory://"
            response = client.get("/worker-healthz/")

        data = json.loads(response.content)
        assert "detail" in data
        assert "memory://" in data["detail"]

    def test_memory_broker_includes_broker_url_in_dev(self, client):
        with patch("network.health_views.settings") as mock_settings:
            mock_settings.CELERY_BROKER_URL = "memory://"
            response = client.get("/worker-healthz/")

        data = json.loads(response.content)
        assert data.get("broker_url") == "memory://"


@pytest.mark.django_db
class TestReadyzCelery:
    """Tests for the Celery worker liveness check in /readyz/."""

    def test_readyz_200_when_celery_worker_alive(self, client):
        """Worker responds to ping → 200 and celery: ok."""
        with patch("network.health_views._check_celery") as mock_check:
            def side_effect(checks):
                checks["celery"] = "ok"
                return 200
            mock_check.side_effect = side_effect
            response = client.get("/readyz/")

        assert response.status_code == 200
        data = json.loads(response.content)
        assert data["celery"] == "ok"
        assert data["status"] == "ok"

    def test_readyz_503_when_no_celery_worker(self, client):
        """No worker responds to ping → 503 and celery: error."""
        with patch("network.health_views._check_celery") as mock_check:
            def side_effect(checks):
                checks["celery"] = "error"
                return 503
            mock_check.side_effect = side_effect
            response = client.get("/readyz/")

        assert response.status_code == 503
        data = json.loads(response.content)
        assert data["celery"] == "error"
        assert data["status"] == "error"

    def test_readyz_200_when_broker_not_configured(self, client):
        """No CELERY_BROKER_URL → check skipped, endpoint still returns 200."""
        with patch("network.health_views._check_celery") as mock_check:
            def side_effect(checks):
                checks["celery"] = "skipped"
                return 200
            mock_check.side_effect = side_effect
            response = client.get("/readyz/")

        assert response.status_code == 200
        data = json.loads(response.content)
        assert data["celery"] == "skipped"

    def test_check_celery_skipped_when_no_broker_url(self):
        """_check_celery sets 'skipped' and returns 200 when CELERY_BROKER_URL env var is absent."""
        import os

        from network.health_views import _check_celery

        with patch.dict("os.environ", {}, clear=False):
            os.environ.pop("CELERY_BROKER_URL", None)
            checks: dict = {}
            status = _check_celery(checks)

        assert status == 200
        assert checks["celery"] == "skipped"

    def test_check_celery_ok_when_worker_responds(self):
        """_check_celery sets 'ok' and returns 200 when ping returns results."""
        from network.health_views import _check_celery

        mock_result = {"worker@host": {"ok": "pong"}}
        with (
            patch.dict("os.environ", {"CELERY_BROKER_URL": "redis://localhost:6379/0"}),
            patch("electronics_network.celery.app") as mock_app,
        ):
            mock_app.control.inspect.return_value.ping.return_value = mock_result
            checks: dict = {}
            status = _check_celery(checks)

        assert status == 200
        assert checks["celery"] == "ok"

    def test_check_celery_error_when_no_workers_respond(self):
        """_check_celery sets 'error' and returns 503 when ping returns empty/None."""
        from network.health_views import _check_celery

        with (
            patch.dict("os.environ", {"CELERY_BROKER_URL": "redis://localhost:6379/0"}),
            patch("electronics_network.celery.app") as mock_app,
        ):
            mock_app.control.inspect.return_value.ping.return_value = None
            checks: dict = {}
            status = _check_celery(checks)

        assert status == 503
        assert checks["celery"] == "error"

    def test_check_celery_error_on_exception(self):
        """_check_celery sets 'error' and returns 503 on unexpected exception."""
        from network.health_views import _check_celery

        with (
            patch.dict("os.environ", {"CELERY_BROKER_URL": "redis://localhost:6379/0"}),
            patch("electronics_network.celery.app") as mock_app,
        ):
            mock_app.control.inspect.side_effect = Exception("broker unreachable")
            checks: dict = {}
            status = _check_celery(checks)

        assert status == 503
        assert checks["celery"] == "error"
