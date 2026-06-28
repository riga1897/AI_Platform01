"""
Тесты REST API эндпоинтов data_sync.

Покрытие:
- POST /api/v1/data-sync/import/              — запустить импорт
- GET  /api/v1/data-sync/import/{id}/         — статус ImportJob
- POST /api/v1/data-sync/export/              — запустить экспорт
- GET  /api/v1/data-sync/export/{id}/download/ — скачать готовый файл

Права доступа: только IsActiveEmployee.
Celery-задачи мокаются через unittest.mock.patch, чтобы не требовать брокер.
"""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from data_sync.models import ExportJob, ImportJob
from network.models import UserProfile

# ---------------------------------------------------------------------------
# helpers / fixtures
# ---------------------------------------------------------------------------

_IMPORT_URL = "/api/v1/data-sync/import/"
_EXPORT_URL = "/api/v1/data-sync/export/"


def _make_employee(username: str = "emp") -> User:
    user = User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="testpass123",
        is_active=True,
        is_staff=False,
    )
    profile = user.profile
    profile.account_type = UserProfile.AccountType.EMPLOYEE
    profile.save()
    return user


def _make_customer(username: str = "cust") -> User:
    user = User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="testpass123",
        is_active=True,
        is_staff=False,
    )
    profile = user.profile
    profile.account_type = UserProfile.AccountType.CUSTOMER
    profile.save()
    return user


@pytest.fixture()
def employee_user(db) -> User:
    return _make_employee()


@pytest.fixture()
def customer_user(db) -> User:
    return _make_customer()


@pytest.fixture()
def emp_client(employee_user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=employee_user)
    return c


@pytest.fixture()
def anon_client() -> APIClient:
    return APIClient()


@pytest.fixture()
def cust_client(customer_user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=customer_user)
    return c


def _csv_file(name: str = "nodes.csv") -> io.BytesIO:
    """Минимальный CSV для тестов (не важно содержание — задача мокается)."""
    content = b"name,node_type\nTest,FACTORY\n"
    buf = io.BytesIO(content)
    buf.name = name
    return buf


# ---------------------------------------------------------------------------
# ImportJob — POST /api/v1/data-sync/import/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestImportJobCreate:
    def test_employee_creates_job_returns_201(self, emp_client, tmp_path):
        """Сотрудник загружает файл → 201, ImportJob создан со статусом PENDING."""
        with (
            patch("data_sync.tasks.run_import_job.delay") as mock_delay,
            patch("data_sync.views._IMPORTS_DIR", tmp_path / "imports"),
        ):
            mock_delay.return_value = MagicMock()

            response = emp_client.post(
                _IMPORT_URL,
                data={
                    "file": _csv_file("nodes.csv"),
                    "model_name": "nodes",
                    "file_format": "csv",
                    "import_mode": "upsert",
                },
                format="multipart",
            )

        assert response.status_code == 201
        data = response.json()
        assert data["status"] == "PENDING"
        assert data["model_name"] == "nodes"
        assert data["file_format"] == "csv"
        assert data["import_mode"] == "upsert"
        assert "id" in data
        assert ImportJob.objects.filter(pk=data["id"]).exists()

    def test_task_enqueued_with_job_id(self, emp_client, tmp_path):
        """При создании ImportJob вызывается run_import_job.delay."""
        with patch("data_sync.tasks.run_import_job.delay") as mock_delay:
            mock_delay.return_value = MagicMock()
            emp_client.post(
                _IMPORT_URL,
                data={
                    "file": _csv_file("nodes.csv"),
                    "model_name": "nodes",
                    "file_format": "csv",
                    "import_mode": "upsert",
                },
                format="multipart",
            )

        assert mock_delay.called
        call_args = mock_delay.call_args
        job_id = call_args[0][0]
        assert ImportJob.objects.filter(pk=job_id).exists()

    def test_default_import_mode_is_upsert(self, emp_client):
        """Если import_mode не передан — используется 'upsert'."""
        with patch("data_sync.tasks.run_import_job.delay"):
            response = emp_client.post(
                _IMPORT_URL,
                data={
                    "file": _csv_file(),
                    "model_name": "products",
                    "file_format": "csv",
                },
                format="multipart",
            )

        assert response.status_code == 201
        assert response.json()["import_mode"] == "upsert"

    def test_missing_file_returns_400(self, emp_client):
        """Отсутствие файла → 400."""
        response = emp_client.post(
            _IMPORT_URL,
            data={"model_name": "nodes", "file_format": "csv"},
            format="multipart",
        )
        assert response.status_code == 400
        assert "file" in response.json()

    def test_invalid_model_name_returns_400(self, emp_client):
        """Неизвестная модель → 400."""
        response = emp_client.post(
            _IMPORT_URL,
            data={
                "file": _csv_file(),
                "model_name": "unknown_model",
                "file_format": "csv",
            },
            format="multipart",
        )
        assert response.status_code == 400
        assert "model_name" in response.json()

    def test_invalid_file_format_returns_400(self, emp_client):
        """Неизвестный формат файла → 400."""
        response = emp_client.post(
            _IMPORT_URL,
            data={
                "file": _csv_file(),
                "model_name": "nodes",
                "file_format": "txt",
            },
            format="multipart",
        )
        assert response.status_code == 400
        assert "file_format" in response.json()

    def test_invalid_import_mode_returns_400(self, emp_client):
        """Неизвестный режим импорта → 400."""
        response = emp_client.post(
            _IMPORT_URL,
            data={
                "file": _csv_file(),
                "model_name": "nodes",
                "file_format": "csv",
                "import_mode": "magic",
            },
            format="multipart",
        )
        assert response.status_code == 400
        assert "import_mode" in response.json()

    def test_unauthenticated_returns_401(self, anon_client):
        """Анонимный запрос → 401."""
        response = anon_client.post(
            _IMPORT_URL,
            data={"file": _csv_file(), "model_name": "nodes", "file_format": "csv"},
            format="multipart",
        )
        assert response.status_code == 401

    def test_customer_returns_403(self, cust_client):
        """Покупатель (не сотрудник) → 403."""
        response = cust_client.post(
            _IMPORT_URL,
            data={"file": _csv_file(), "model_name": "nodes", "file_format": "csv"},
            format="multipart",
        )
        assert response.status_code == 403

    def test_json_format_accepted(self, emp_client):
        """Загрузка JSON-файла проходит валидацию."""
        json_buf = io.BytesIO(b'[{"name": "Test"}]')
        json_buf.name = "data.json"
        with patch("data_sync.tasks.run_import_job.delay"):
            response = emp_client.post(
                _IMPORT_URL,
                data={"file": json_buf, "model_name": "nodes", "file_format": "json"},
                format="multipart",
            )
        assert response.status_code == 201
        assert response.json()["file_format"] == "json"

    def test_xlsx_format_accepted(self, emp_client):
        """Загрузка XLSX-файла проходит валидацию."""
        xlsx_buf = io.BytesIO(b"PK\x03\x04")
        xlsx_buf.name = "data.xlsx"
        with patch("data_sync.tasks.run_import_job.delay"):
            response = emp_client.post(
                _IMPORT_URL,
                data={"file": xlsx_buf, "model_name": "products", "file_format": "xlsx"},
                format="multipart",
            )
        assert response.status_code == 201
        assert response.json()["file_format"] == "xlsx"

    def test_response_contains_all_required_fields(self, emp_client):
        """Ответ содержит все поля ImportJobSerializer."""
        with patch("data_sync.tasks.run_import_job.delay"):
            response = emp_client.post(
                _IMPORT_URL,
                data={"file": _csv_file(), "model_name": "nodes", "file_format": "csv"},
                format="multipart",
            )
        data = response.json()
        expected_fields = {
            "id",
            "file_name",
            "model_name",
            "file_format",
            "import_mode",
            "status",
            "records_created",
            "records_updated",
            "records_failed",
            "errors",
            "created_at",
            "completed_at",
        }
        assert expected_fields.issubset(data.keys())


# ---------------------------------------------------------------------------
# ImportJob — GET /api/v1/data-sync/import/{id}/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestImportJobRetrieve:
    @pytest.fixture()
    def import_job(self, db) -> ImportJob:
        return ImportJob.objects.create(
            file_name="nodes.csv",
            model_name="nodes",
            file_format="csv",
            import_mode="upsert",
            status=ImportJob.Status.DONE,
            records_created=5,
            records_updated=2,
            records_failed=0,
        )

    def test_employee_gets_job_status(self, emp_client, import_job):
        """Сотрудник получает статус ImportJob → 200."""
        response = emp_client.get(f"{_IMPORT_URL}{import_job.pk}/")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == import_job.pk
        assert data["status"] == "DONE"
        assert data["records_created"] == 5
        assert data["records_updated"] == 2
        assert data["model_name"] == "nodes"

    def test_not_found_returns_404(self, emp_client):
        """Несуществующий ID → 404."""
        response = emp_client.get(f"{_IMPORT_URL}999999/")
        assert response.status_code == 404

    def test_unauthenticated_returns_401(self, anon_client, import_job):
        """Анонимный запрос → 401."""
        response = anon_client.get(f"{_IMPORT_URL}{import_job.pk}/")
        assert response.status_code == 401

    def test_customer_returns_403(self, cust_client, import_job):
        """Покупатель → 403."""
        response = cust_client.get(f"{_IMPORT_URL}{import_job.pk}/")
        assert response.status_code == 403

    def test_pending_job_status(self, emp_client, db):
        """Задание со статусом PENDING возвращает PENDING."""
        job = ImportJob.objects.create(
            file_name="data.csv",
            model_name="products",
            file_format="csv",
            import_mode="insert_only",
            status=ImportJob.Status.PENDING,
        )
        response = emp_client.get(f"{_IMPORT_URL}{job.pk}/")
        assert response.status_code == 200
        assert response.json()["status"] == "PENDING"

    def test_failed_job_has_errors(self, emp_client, db):
        """FAILED задание возвращает текст ошибки."""
        job = ImportJob.objects.create(
            file_name="bad.csv",
            model_name="nodes",
            file_format="csv",
            import_mode="upsert",
            status=ImportJob.Status.FAILED,
            errors="File parse error",
        )
        response = emp_client.get(f"{_IMPORT_URL}{job.pk}/")
        data = response.json()
        assert data["status"] == "FAILED"
        assert "File parse error" in data["errors"]


# ---------------------------------------------------------------------------
# ExportJob — POST /api/v1/data-sync/export/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestExportJobCreate:
    def test_employee_creates_export_job(self, emp_client):
        """Сотрудник запускает экспорт → 201, ExportJob создан."""
        with patch("data_sync.tasks.run_export_job.delay") as mock_delay:
            mock_delay.return_value = MagicMock()
            response = emp_client.post(
                _EXPORT_URL,
                data={"model_name": "nodes", "file_format": "csv"},
                format="json",
            )

        assert response.status_code == 201
        data = response.json()
        assert data["status"] == "PENDING"
        assert data["model_name"] == "nodes"
        assert data["file_format"] == "csv"
        assert "id" in data
        assert ExportJob.objects.filter(pk=data["id"]).exists()

    def test_task_enqueued_with_job_id(self, emp_client):
        """При создании ExportJob вызывается run_export_job.delay."""
        with patch("data_sync.tasks.run_export_job.delay") as mock_delay:
            mock_delay.return_value = MagicMock()
            emp_client.post(
                _EXPORT_URL,
                data={"model_name": "nodes", "file_format": "csv"},
                format="json",
            )

        assert mock_delay.called
        job_id = mock_delay.call_args[0][0]
        assert ExportJob.objects.filter(pk=job_id).exists()

    def test_node_id_filter_stored_in_job(self, emp_client):
        """node_id_filter сохраняется в ExportJob."""
        with patch("data_sync.tasks.run_export_job.delay"):
            response = emp_client.post(
                _EXPORT_URL,
                data={"model_name": "products", "file_format": "json", "node_id_filter": 42},
                format="json",
            )

        assert response.status_code == 201
        job = ExportJob.objects.get(pk=response.json()["id"])
        assert job.node_id_filter == 42

    def test_node_id_filter_optional(self, emp_client):
        """Без node_id_filter поле равно null."""
        with patch("data_sync.tasks.run_export_job.delay"):
            response = emp_client.post(
                _EXPORT_URL,
                data={"model_name": "nodes", "file_format": "xlsx"},
                format="json",
            )

        assert response.status_code == 201
        assert response.json()["node_id_filter"] is None

    def test_invalid_model_name_returns_400(self, emp_client):
        """Неизвестная модель → 400."""
        response = emp_client.post(
            _EXPORT_URL,
            data={"model_name": "invoices", "file_format": "csv"},
            format="json",
        )
        assert response.status_code == 400
        assert "model_name" in response.json()

    def test_invalid_file_format_returns_400(self, emp_client):
        """Неизвестный формат → 400."""
        response = emp_client.post(
            _EXPORT_URL,
            data={"model_name": "nodes", "file_format": "xml"},
            format="json",
        )
        assert response.status_code == 400
        assert "file_format" in response.json()

    def test_missing_model_name_returns_400(self, emp_client):
        """Отсутствие model_name → 400."""
        response = emp_client.post(
            _EXPORT_URL,
            data={"file_format": "csv"},
            format="json",
        )
        assert response.status_code == 400

    def test_unauthenticated_returns_401(self, anon_client):
        """Анонимный запрос → 401."""
        response = anon_client.post(
            _EXPORT_URL,
            data={"model_name": "nodes", "file_format": "csv"},
            format="json",
        )
        assert response.status_code == 401

    def test_customer_returns_403(self, cust_client):
        """Покупатель → 403."""
        response = cust_client.post(
            _EXPORT_URL,
            data={"model_name": "nodes", "file_format": "csv"},
            format="json",
        )
        assert response.status_code == 403

    def test_output_path_stored_in_job(self, emp_client):
        """output_path сохраняется в ExportJob и содержит model_name и file_format."""
        with patch("data_sync.tasks.run_export_job.delay"):
            response = emp_client.post(
                _EXPORT_URL,
                data={"model_name": "products", "file_format": "csv"},
                format="json",
            )

        job = ExportJob.objects.get(pk=response.json()["id"])
        assert "products" in job.output_path
        assert ".csv" in job.output_path

    def test_response_contains_all_required_fields(self, emp_client):
        """Ответ содержит все поля ExportJobSerializer."""
        with patch("data_sync.tasks.run_export_job.delay"):
            response = emp_client.post(
                _EXPORT_URL,
                data={"model_name": "nodes", "file_format": "csv"},
                format="json",
            )
        data = response.json()
        expected_fields = {
            "id",
            "model_name",
            "file_format",
            "node_id_filter",
            "status",
            "records_exported",
            "errors",
            "created_at",
            "completed_at",
        }
        assert expected_fields.issubset(data.keys())


# ---------------------------------------------------------------------------
# ExportJob — GET /api/v1/data-sync/export/{id}/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestExportJobRetrieve:
    @pytest.fixture()
    def export_job(self, db, tmp_path) -> ExportJob:
        return ExportJob.objects.create(
            model_name="nodes",
            file_format="csv",
            output_path=str(tmp_path / "nodes.csv"),
            status=ExportJob.Status.DONE,
            records_exported=10,
        )

    def test_employee_gets_job_status(self, emp_client, export_job):
        """Сотрудник получает статус ExportJob → 200."""
        response = emp_client.get(f"{_EXPORT_URL}{export_job.pk}/")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == export_job.pk
        assert data["status"] == "DONE"
        assert data["records_exported"] == 10

    def test_not_found_returns_404(self, emp_client):
        """Несуществующий ID → 404."""
        response = emp_client.get(f"{_EXPORT_URL}999999/")
        assert response.status_code == 404

    def test_unauthenticated_returns_401(self, anon_client, export_job):
        """Анонимный запрос → 401."""
        response = anon_client.get(f"{_EXPORT_URL}{export_job.pk}/")
        assert response.status_code == 401

    def test_customer_returns_403(self, cust_client, export_job):
        """Покупатель → 403."""
        response = cust_client.get(f"{_EXPORT_URL}{export_job.pk}/")
        assert response.status_code == 403


# ---------------------------------------------------------------------------
# ExportJob download — GET /api/v1/data-sync/export/{id}/download/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestExportJobDownload:
    def _make_done_job(self, tmp_path: Path, content: bytes = b"col\nval\n") -> ExportJob:
        """Создаёт ExportJob со статусом DONE и реальным файлом на диске."""
        file_path = tmp_path / "export.csv"
        file_path.write_bytes(content)
        return ExportJob.objects.create(
            model_name="nodes",
            file_format="csv",
            output_path=str(file_path),
            status=ExportJob.Status.DONE,
            records_exported=1,
        )

    def test_download_done_job_returns_200(self, emp_client, tmp_path):
        """DONE задание с существующим файлом → 200 с содержимым файла."""
        content = b"name,node_type\nTest,FACTORY\n"
        job = self._make_done_job(tmp_path, content)

        response = emp_client.get(f"{_EXPORT_URL}{job.pk}/download/")

        assert response.status_code == 200
        assert response.getvalue() == content

    def test_download_sets_content_disposition(self, emp_client, tmp_path):
        """Заголовок Content-Disposition содержит имя файла."""
        job = self._make_done_job(tmp_path)
        response = emp_client.get(f"{_EXPORT_URL}{job.pk}/download/")

        assert response.status_code == 200
        disposition = response.get("Content-Disposition", "")
        assert "attachment" in disposition
        assert "export.csv" in disposition

    def test_download_pending_job_returns_409(self, emp_client, db, tmp_path):
        """PENDING задание → 409 Conflict."""
        job = ExportJob.objects.create(
            model_name="nodes",
            file_format="csv",
            output_path=str(tmp_path / "nodes.csv"),
            status=ExportJob.Status.PENDING,
        )
        response = emp_client.get(f"{_EXPORT_URL}{job.pk}/download/")
        assert response.status_code == 409
        assert "PENDING" in response.json()["detail"]

    def test_download_running_job_returns_409(self, emp_client, db, tmp_path):
        """RUNNING задание → 409 Conflict."""
        job = ExportJob.objects.create(
            model_name="nodes",
            file_format="csv",
            output_path=str(tmp_path / "nodes.csv"),
            status=ExportJob.Status.RUNNING,
        )
        response = emp_client.get(f"{_EXPORT_URL}{job.pk}/download/")
        assert response.status_code == 409

    def test_download_failed_job_returns_409(self, emp_client, db, tmp_path):
        """FAILED задание → 409 Conflict."""
        job = ExportJob.objects.create(
            model_name="nodes",
            file_format="csv",
            output_path=str(tmp_path / "nodes.csv"),
            status=ExportJob.Status.FAILED,
            errors="Something went wrong",
        )
        response = emp_client.get(f"{_EXPORT_URL}{job.pk}/download/")
        assert response.status_code == 409

    def test_download_file_missing_on_disk_returns_404(self, emp_client, db, tmp_path):
        """DONE задание, но файл удалён с диска → 404."""
        job = ExportJob.objects.create(
            model_name="nodes",
            file_format="csv",
            output_path=str(tmp_path / "ghost.csv"),
            status=ExportJob.Status.DONE,
        )
        response = emp_client.get(f"{_EXPORT_URL}{job.pk}/download/")
        assert response.status_code == 404
        assert "не найден" in response.json()["detail"]

    def test_download_nonexistent_job_returns_404(self, emp_client):
        """Несуществующий job_id → 404."""
        response = emp_client.get(f"{_EXPORT_URL}999999/download/")
        assert response.status_code == 404

    def test_download_unauthenticated_returns_401(self, anon_client, db, tmp_path):
        """Анонимный запрос → 401."""
        job = self._make_done_job(tmp_path)
        response = anon_client.get(f"{_EXPORT_URL}{job.pk}/download/")
        assert response.status_code == 401

    def test_download_customer_returns_403(self, cust_client, db, tmp_path):
        """Покупатель → 403."""
        job = self._make_done_job(tmp_path)
        response = cust_client.get(f"{_EXPORT_URL}{job.pk}/download/")
        assert response.status_code == 403

    def test_download_json_export(self, emp_client, tmp_path):
        """JSON экспорт скачивается корректно."""
        content = b'[{"name": "Test"}]'
        file_path = tmp_path / "export.json"
        file_path.write_bytes(content)
        job = ExportJob.objects.create(
            model_name="nodes",
            file_format="json",
            output_path=str(file_path),
            status=ExportJob.Status.DONE,
            records_exported=1,
        )

        response = emp_client.get(f"{_EXPORT_URL}{job.pk}/download/")
        assert response.status_code == 200
        assert response.getvalue() == content
