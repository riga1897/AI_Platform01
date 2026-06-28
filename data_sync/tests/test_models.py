"""
Тесты моделей ImportJob и ExportJob.
"""

from __future__ import annotations

import pytest
from pathlib import Path

from data_sync.models import ExportJob, ImportJob


@pytest.mark.django_db
class TestImportJob:
    def test_str_pending(self):
        job = ImportJob(file_name="nodes.csv", model_name="nodes", status=ImportJob.Status.PENDING)
        result = str(job)
        assert "nodes" in result
        assert "PENDING" in result

    def test_str_done(self):
        job = ImportJob(file_name="p.csv", model_name="products", status=ImportJob.Status.DONE)
        result = str(job)
        assert "products" in result
        assert "DONE" in result

    def test_status_choices(self):
        choices = [s.value for s in ImportJob.Status]
        assert "PENDING" in choices
        assert "RUNNING" in choices
        assert "DONE" in choices
        assert "FAILED" in choices

    def test_defaults(self):
        job = ImportJob(
            file_name="a.csv",
            model_name="nodes",
            file_format="csv",
            import_mode="upsert",
        )
        assert job.status == ImportJob.Status.PENDING
        assert job.records_created == 0
        assert job.records_updated == 0
        assert job.records_failed == 0
        assert job.errors == ""


@pytest.mark.django_db
class TestExportJob:
    def test_str(self):
        job = ExportJob(model_name="nodes", file_format="csv", output_path=str(Path("tmp") / "out.csv"))
        assert "nodes" in str(job)

    def test_status_choices(self):
        choices = [s.value for s in ExportJob.Status]
        assert "PENDING" in choices
        assert "DONE" in choices
        assert "FAILED" in choices

    def test_defaults(self):
        job = ExportJob(model_name="nodes", file_format="csv", output_path=str(Path("tmp") / "out.csv"))
        assert job.status == ExportJob.Status.PENDING
        assert job.records_exported == 0
        assert job.errors == ""
