"""
Celery application для electronics_network.

Используется как брокер задач для фонового выполнения мультиагентных пайплайнов.
Брокер: sqla+postgresql:// (SQLAlchemy поверх PostgreSQL) в Replit/dev-окружении —
  вычисляется автоматически из DATABASE_URL (config.py::compute_celery_broker_url).
  Пакет sqlalchemy обязателен (добавлен в pyproject.toml).
В Docker/prod рекомендуется Redis: задать CELERY_BROKER_URL=redis://redis:6379/0.

Task failure monitoring
-----------------------
Сигналы Celery task_failure / task_success подключаются через
``network.task_monitoring.connect_task_monitoring()``.
При N последовательных сбоях одной задачи (дефолт N=3) отправляется
Sentry-событие уровня CRITICAL — операторы получают уведомление.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "electronics_network.settings")

app = Celery("electronics_network")

app.config_from_object("django.conf:settings", namespace="CELERY")

app.autodiscover_tasks()

# Connect task-level failure monitoring signals (safe to call multiple times).
from network.task_monitoring import connect_task_monitoring  # noqa: E402

connect_task_monitoring()
