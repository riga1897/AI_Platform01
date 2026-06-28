"""
Tests for /api/v1/tasks/health/ endpoint (TaskHealthView).

Coverage:
- Anonymous user → 403
- Non-admin authenticated user → 403
- Admin user → 200 with correct shape
- Correct failure_rate calculation
- Sorting by failure_rate descending
- Custom hours parameter (default 24, max clamp 168)
- Empty TaskResult table → total=0
"""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

User = get_user_model()

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client():
    user = User.objects.create_superuser(
        username="admin_health",
        email="admin_health@example.com",
        password="AdminPass!123",
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def regular_client():
    user = User.objects.create_user(
        username="regular_health",
        email="regular_health@example.com",
        password="RegPass!123",
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client


URL = "/api/v1/tasks/health/"


class TestTaskHealthPermissions:
    def test_anonymous_returns_403(self):
        client = APIClient()
        resp = client.get(URL)
        assert resp.status_code in (401, 403)

    def test_regular_user_returns_403(self, regular_client):
        resp = regular_client.get(URL)
        assert resp.status_code == 403

    def test_admin_returns_200(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        resp = admin_client.get(URL)
        assert resp.status_code == 200


class TestTaskHealthResponseShape:
    def test_empty_db_returns_correct_shape(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        resp = admin_client.get(URL)
        assert resp.status_code == 200
        data = resp.json()
        assert "window_hours" in data
        assert "since" in data
        assert "total" in data
        assert "by_status" in data
        assert "tasks" in data
        assert data["total"] == 0
        assert data["tasks"] == []

    def test_default_window_is_24h(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        resp = admin_client.get(URL)
        assert resp.json()["window_hours"] == 24

    def test_custom_hours_parameter(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        resp = admin_client.get(URL + "?hours=12")
        assert resp.json()["window_hours"] == 12

    def test_hours_clamped_to_168(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        resp = admin_client.get(URL + "?hours=9999")
        assert resp.json()["window_hours"] == 168

    def test_invalid_hours_defaults_to_24(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        resp = admin_client.get(URL + "?hours=notanumber")
        assert resp.json()["window_hours"] == 24


class TestTaskHealthWithResults:
    def _create_result(self, task_name: str, status: str, hours_ago: float = 1.0):
        from django_celery_results.models import TaskResult

        done_at = timezone.now() - timedelta(hours=hours_ago)
        obj = TaskResult.objects.create(
            task_id=f"{task_name}-{status}-{hours_ago}-{uuid4()}",
            task_name=task_name,
            status=status,
            content_type="application/json",
            content_encoding="utf-8",
            result='"ok"',
        )
        TaskResult.objects.filter(pk=obj.pk).update(date_done=done_at)
        obj.refresh_from_db()
        return obj

    def test_counts_successes_and_failures(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        task_name = "myapp.tasks.import_data"
        self._create_result(task_name, "SUCCESS")
        self._create_result(task_name, "SUCCESS")
        self._create_result(task_name, "FAILURE")

        resp = admin_client.get(URL)
        data = resp.json()
        assert data["total"] == 3

        task_row = next(t for t in data["tasks"] if t["task_name"] == task_name)
        assert task_row["success"] == 2
        assert task_row["failure"] == 1
        assert task_row["total"] == 3
        assert abs(task_row["failure_rate"] - 0.333) < 0.01

    def test_sorted_by_failure_rate_descending(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        self._create_result("tasks.stable", "SUCCESS")
        self._create_result("tasks.stable", "SUCCESS")
        self._create_result("tasks.flaky", "SUCCESS")
        self._create_result("tasks.flaky", "FAILURE")
        self._create_result("tasks.broken", "FAILURE")

        resp = admin_client.get(URL)
        tasks = resp.json()["tasks"]
        rates = [t["failure_rate"] for t in tasks]
        assert rates == sorted(rates, reverse=True)

    def test_excludes_old_results_outside_window(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        self._create_result("tasks.old_task", "FAILURE", hours_ago=25)
        self._create_result("tasks.recent_task", "SUCCESS", hours_ago=1)

        resp = admin_client.get(URL + "?hours=24")
        data = resp.json()
        task_names = [t["task_name"] for t in data["tasks"]]
        assert "tasks.old_task" not in task_names
        assert "tasks.recent_task" in task_names

    def test_by_status_aggregate(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        self._create_result("tasks.a", "SUCCESS")
        self._create_result("tasks.b", "FAILURE")
        self._create_result("tasks.c", "RETRY")

        resp = admin_client.get(URL)
        by_status = resp.json()["by_status"]
        assert by_status.get("SUCCESS", 0) >= 1
        assert by_status.get("FAILURE", 0) >= 1
        assert by_status.get("RETRY", 0) >= 1

    def test_zero_failure_rate_for_all_success(self, admin_client):
        from django_celery_results.models import TaskResult

        TaskResult.objects.all().delete()
        self._create_result("tasks.clean", "SUCCESS")
        self._create_result("tasks.clean", "SUCCESS")

        resp = admin_client.get(URL)
        task_row = next(t for t in resp.json()["tasks"] if t["task_name"] == "tasks.clean")
        assert task_row["failure_rate"] == 0.0
