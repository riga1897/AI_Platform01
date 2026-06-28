#!/bin/bash
# =============================================================================
# EN Platform — скрипт production-запуска
#
# Собирает React frontend, собирает статику, применяет миграции БД,
# затем запускает gunicorn на порту 8000.
#
# Django напрямую обрабатывает /admin/, /api/, /auth/.
# WhiteNoise отдает статические файлы, включая собранный React bundle.
# SPA catch-all view (electronics_network/spa_views.py) отдает
# frontend/dist/index.html для остальных frontend-маршрутов.
#
# Использование:
#   bash scripts/prod.sh
# =============================================================================
set -e

echo "=== [prod] Устанавливаем зависимости frontend ==="
(cd frontend && npm ci)

echo "=== [prod] Собираем React frontend ==="
(cd frontend && npm run build)

echo "=== [prod] Собираем статические файлы, включая frontend build ==="
poetry run python manage.py collectstatic --noinput --clear

echo "=== [prod] Применяем миграции БД ==="
poetry run python manage.py migrate --noinput

echo "=== [prod] Создаем суперпользователя, если заданы учетные данные ==="
poetry run python manage.py create_superuser

echo "=== [prod] Запускаем Celery worker в фоне ==="
poetry run python -m celery -A electronics_network worker --loglevel=info -c 2 &
CELERY_PID=$!

cleanup() {
  echo "=== [prod] Останавливаем Celery worker ==="
  kill -TERM "$CELERY_PID" 2>/dev/null || true
  wait "$CELERY_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "=== [prod] Запускаем gunicorn на порту 8000 ==="
exec poetry run gunicorn electronics_network.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers 2 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
