"""
/api/v1/tasks/health/ — задачный healthcheck.

Суммирует статистику выполнения Celery-задач за последние N часов,
используя записи из ``django_celery_results.models.TaskResult``.

Доступен только администраторам (IsAdminUser).
Дополняет /worker-healthz/ (брокер), фокусируясь на результатах задач.
"""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import IsAdminUser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


class TaskHealthView(APIView):
    """
    Aggregate recent Celery task failure rates from django-celery-results.

    Query params
    ------------
    ``hours`` — lookback window in hours (default: 24, max: 168).

    Response shape
    --------------
    ::

        {
          "window_hours": 24,
          "since": "2026-05-05T12:00:00Z",
          "total": 120,
          "by_status": {"SUCCESS": 110, "FAILURE": 8, "RETRY": 2},
          "tasks": [
            {
              "task_name": "ai_assistant.tasks.run_pipeline_task",
              "total": 30,
              "success": 28,
              "failure": 2,
              "retry": 0,
              "failure_rate": 0.067
            },
            ...
          ]
        }

    ``failure_rate`` is rounded to 3 decimal places (0.0 – 1.0).
    Tasks with no results in the window are excluded.
    Results are sorted by failure_rate descending (highest-risk first).
    """

    permission_classes = [IsAdminUser]

    @extend_schema(
        summary="Сводка состояния Celery-задач",
        description=(
            "Возвращает агрегированную статистику результатов Celery-задач за последние N часов "
            "(по умолчанию 24ч, максимум 168ч). Только для администраторов. "
            "Дополняет /worker-healthz/, который проверяет подключение к брокеру."
        ),
        parameters=[
            OpenApiParameter(
                name="hours",
                description="Окно просмотра в часах (по умолчанию: 24, максимум: 168).",
                required=False,
                type=int,
                location=OpenApiParameter.QUERY,
            )
        ],
        responses={200: None},
        tags=["tasks"],
    )
    def get(self, request: Request) -> Response:
        from django_celery_results.models import TaskResult

        try:
            hours = max(1, min(int(request.query_params.get("hours", 24)), 168))
        except (TypeError, ValueError):
            hours = 24

        since = timezone.now() - timedelta(hours=hours)
        qs = TaskResult.objects.filter(date_done__gte=since)

        total = qs.count()
        by_status: dict[str, int] = {}
        for row in qs.values("status").distinct():
            status_val = row["status"]
            by_status[status_val] = qs.filter(status=status_val).count()

        task_names = list(qs.values_list("task_name", flat=True).distinct())

        tasks_summary = []
        for name in task_names:
            task_qs = qs.filter(task_name=name)
            t_total = task_qs.count()
            t_success = task_qs.filter(status="SUCCESS").count()
            t_failure = task_qs.filter(status="FAILURE").count()
            t_retry = task_qs.filter(status="RETRY").count()
            failure_rate = round(t_failure / t_total, 3) if t_total else 0.0
            tasks_summary.append(
                {
                    "task_name": name,
                    "total": t_total,
                    "success": t_success,
                    "failure": t_failure,
                    "retry": t_retry,
                    "failure_rate": failure_rate,
                }
            )

        tasks_summary.sort(key=lambda x: x["failure_rate"], reverse=True)

        return Response(
            {
                "window_hours": hours,
                "since": since.isoformat(),
                "total": total,
                "by_status": by_status,
                "tasks": tasks_summary,
            }
        )
