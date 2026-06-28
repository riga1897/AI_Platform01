"""
Тесты задачи cleanup_stale_pipelines.

Покрытие:
- Stale RUNNING pipeline (updated_at > 30 минут) -> FAILED
- Свежий RUNNING pipeline (updated_at < 30 минут) -> не затрагивается
- Pipeline в статусе COMPLETED/FAILED/PENDING -> не затрагивается
- Несколько stale pipeline'ов за раз
- Результирующее сообщение содержит описание причины
- Beat-расписание зарегистрировано в settings.CELERY_BEAT_SCHEDULE
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from ai_assistant.models import AgentPipeline
from ai_assistant.tasks import STALE_PIPELINE_MINUTES, cleanup_stale_pipelines

User = get_user_model()

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_pipeline(
    status: str = AgentPipeline.Status.RUNNING,
    minutes_old: int = 0,
) -> AgentPipeline:
    pipeline = AgentPipeline.objects.create(
        task="Test task",
        status=status,
    )
    if minutes_old:
        AgentPipeline.objects.filter(pk=pipeline.pk).update(
            updated_at=timezone.now() - timedelta(minutes=minutes_old)
        )
        pipeline.refresh_from_db()
    return pipeline


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestStalePipelineDetection:
    def test_stale_running_pipeline_marked_failed(self) -> None:
        """Pipeline застрявший в RUNNING дольше порога -> переводится в FAILED."""
        pipeline = _make_pipeline(
            status=AgentPipeline.Status.RUNNING,
            minutes_old=STALE_PIPELINE_MINUTES + 1,
        )

        result = cleanup_stale_pipelines()

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.FAILED
        assert result["marked_failed"] == 1

    def test_fresh_running_pipeline_not_touched(self) -> None:
        """Свежий RUNNING pipeline (< порога) -> статус не меняется."""
        pipeline = _make_pipeline(
            status=AgentPipeline.Status.RUNNING,
            minutes_old=STALE_PIPELINE_MINUTES - 1,
        )

        result = cleanup_stale_pipelines()

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.RUNNING
        assert result["marked_failed"] == 0

    def test_completed_pipeline_not_touched(self) -> None:
        """Pipeline в статусе COMPLETED -> не затрагивается."""
        pipeline = _make_pipeline(
            status=AgentPipeline.Status.COMPLETED,
            minutes_old=STALE_PIPELINE_MINUTES + 10,
        )

        cleanup_stale_pipelines()

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.COMPLETED

    def test_failed_pipeline_not_touched(self) -> None:
        """Pipeline в статусе FAILED -> не затрагивается повторно."""
        pipeline = _make_pipeline(
            status=AgentPipeline.Status.FAILED,
            minutes_old=STALE_PIPELINE_MINUTES + 10,
        )

        cleanup_stale_pipelines()

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.FAILED

    def test_pending_pipeline_not_touched(self) -> None:
        """Pipeline в статусе PENDING -> не затрагивается."""
        pipeline = _make_pipeline(
            status=AgentPipeline.Status.PENDING,
            minutes_old=STALE_PIPELINE_MINUTES + 10,
        )

        cleanup_stale_pipelines()

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.PENDING

    def test_multiple_stale_pipelines_all_marked_failed(self) -> None:
        """Несколько stale pipeline'ов — все помечаются FAILED."""
        p1 = _make_pipeline(
            status=AgentPipeline.Status.RUNNING,
            minutes_old=STALE_PIPELINE_MINUTES + 5,
        )
        p2 = _make_pipeline(
            status=AgentPipeline.Status.RUNNING,
            minutes_old=STALE_PIPELINE_MINUTES + 60,
        )
        p3 = _make_pipeline(
            status=AgentPipeline.Status.RUNNING,
            minutes_old=STALE_PIPELINE_MINUTES - 1,
        )

        result = cleanup_stale_pipelines()

        p1.refresh_from_db()
        p2.refresh_from_db()
        p3.refresh_from_db()

        assert p1.status == AgentPipeline.Status.FAILED
        assert p2.status == AgentPipeline.Status.FAILED
        assert p3.status == AgentPipeline.Status.RUNNING
        assert result["marked_failed"] == 2

    def test_result_message_contains_reason(self) -> None:
        """Поле result содержит понятное описание причины сбоя."""
        pipeline = _make_pipeline(
            status=AgentPipeline.Status.RUNNING,
            minutes_old=STALE_PIPELINE_MINUTES + 1,
        )

        cleanup_stale_pipelines()

        pipeline.refresh_from_db()
        assert "FAILED" in pipeline.result
        assert str(STALE_PIPELINE_MINUTES) in pipeline.result

    def test_no_stale_pipelines_returns_zero(self) -> None:
        """При отсутствии зависших pipeline'ов возвращает {"marked_failed": 0}."""
        result = cleanup_stale_pipelines()
        assert result == {"marked_failed": 0}


class TestBeatScheduleRegistration:
    def test_cleanup_task_in_beat_schedule(self) -> None:
        """Задача cleanup_stale_pipelines зарегистрирована в CELERY_BEAT_SCHEDULE."""
        from django.conf import settings

        schedule = settings.CELERY_BEAT_SCHEDULE
        task_names = [entry["task"] for entry in schedule.values()]
        assert "ai_assistant.tasks.cleanup_stale_pipelines" in task_names

    def test_cleanup_task_schedule_interval(self) -> None:
        """Интервал запуска задачи не превышает 15 минут (900 секунд)."""
        from django.conf import settings

        schedule = settings.CELERY_BEAT_SCHEDULE
        for entry in schedule.values():
            if entry["task"] == "ai_assistant.tasks.cleanup_stale_pipelines":
                interval = entry["schedule"]
                assert isinstance(interval, int)
                assert interval <= 900, (
                    f"Интервал {interval}s слишком большой — зависший pipeline "
                    "может долго оставаться необнаруженным."
                )
                break
