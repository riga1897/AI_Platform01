#!/bin/bash
# =============================================================================
# EN Platform — скрипт production-сборки (build step в Replit deployment)
#
# Выполняется один раз на этапе сборки deployment.
# Устанавливает зависимости frontend, собирает React bundle и запускает
# collectstatic, чтобы WhiteNoise мог отдавать все статические файлы
# из /app/staticfiles: Django admin CSS/JS и собранный React bundle.
#
# Использование (Replit deployment build command):
#   bash scripts/prod-build.sh
# =============================================================================
set -e

echo "=== [build] Устанавливаем зависимости frontend ==="
(cd frontend && npm ci)

echo "=== [build] Собираем React frontend ==="
(cd frontend && npm run build)

echo "=== [build] Собираем статику Django admin и frontend bundle ==="
poetry run python manage.py collectstatic --noinput --clear
