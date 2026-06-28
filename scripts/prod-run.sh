#!/bin/bash
# =============================================================================
# EN Platform — скрипт production-запуска (run step в Replit deployment)
#
# Выполняется при старте контейнера на каждом deployment.
# Применяет миграции БД, создает суперпользователя при наличии учетных данных,
# затем запускает gunicorn на порту 8000.
#
# Django отдает все с одного порта:
#   /admin/   → Django admin (обрабатывается до SPA catch-all)
#   /api/     → REST API
#   /auth/    → JWT auth endpoints
#   /static/  → WhiteNoise (Django admin CSS/JS + собранный React bundle)
#   *         → spa_index catch-all → frontend/dist/index.html (React SPA)
#
# Использование (Replit deployment run command):
#   bash scripts/prod-run.sh
# =============================================================================
set -e

echo "=== [run] Применяем миграции БД ==="
poetry run python manage.py migrate --noinput

echo "=== [run] Создаем суперпользователя, если заданы учетные данные ==="
poetry run python manage.py create_superuser

echo "=== [run] Запускаем gunicorn на порту 8000 ==="
exec poetry run gunicorn electronics_network.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers 2 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
