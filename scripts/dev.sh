#!/bin/bash
set -e

echo "=== Подготовка backend (миграции, суперпользователь, демо-данные, статика) ==="
# ВАЖНО: migrate должен выполниться ДО запуска Celery-воркера.
# Это обеспечивает существование django_celery_results-таблиц (result backend)
# и kombu_message/kombu_queue-таблиц (SQLAlchemy-брокер) до первой задачи.
poetry run python manage.py migrate --noinput
poetry run python manage.py create_superuser
poetry run python manage.py load_demo_data
echo "=== Сброс demo-согласий 152-ФЗ для MVP-сценария ==="
poetry run python manage.py shell -c "
from electronics_network.config import app_settings
from network.management.commands.load_demo_data import DEMO_USERNAMES
from network.models import UserProfile

usernames = set(DEMO_USERNAMES)
usernames.add(app_settings.django_superuser_username or 'admin')
UserProfile.objects.filter(user__username__in=usernames).update(consent_date=None)
"
poetry run python manage.py collectstatic --noinput --clear

echo "=== Инициализация таблиц Kombu SQLAlchemy (если нужно) ==="
# Явно создаёт kombu_message и kombu_queue в PostgreSQL до старта воркера.
# При Redis-брокере команда завершается без изменений (no-op).
poetry run python manage.py ensure_broker_tables

echo "=== Установка зависимостей frontend (если нужно) ==="
if [ ! -d frontend/node_modules ]; then
  (cd frontend && npm install)
fi

echo "=== Запуск Django (фон, порт 8000, без autoreload) ==="
# --noreload: без StatReloader Django работает одним процессом, без orphan-детей.
# Перезапуск воркфлоу всё равно нужен после правок backend-кода.
poetry run python manage.py runserver 0.0.0.0:8000 --noreload &
DJANGO_PID=$!

echo "=== Запуск Celery-воркера (фон) ==="
# -c 2: два воркер-потока (достаточно для dev, не перегружает Replit).
# --loglevel=info: видны старт/завершение каждой задачи.
# Порядок запуска: migrate → ensure_broker_tables → Django → Celery-воркер.
# Нарушение порядка может привести к потере задач или ошибкам "table not found".
poetry run python -m celery -A electronics_network worker --loglevel=info -c 2 &
CELERY_PID=$!

cleanup() {
  echo "=== Остановка процессов ==="
  kill -TERM "$DJANGO_PID" 2>/dev/null || true
  kill -TERM -- "-$DJANGO_PID" 2>/dev/null || true
  kill -TERM "$CELERY_PID" 2>/dev/null || true
  kill -TERM -- "-$CELERY_PID" 2>/dev/null || true
  wait "$DJANGO_PID" 2>/dev/null || true
  wait "$CELERY_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

cd frontend && exec npm run dev
