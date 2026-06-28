#!/bin/bash
# Post-merge setup: устанавливает зависимости, применяет миграции, собирает статику.
# Запускается автоматически после слияния задач.
set -e

echo "=== post-merge: установка зависимостей backend ==="
poetry install --no-interaction

echo "=== post-merge: установка зависимостей frontend ==="
if [ -f frontend/package.json ]; then
  (cd frontend && npm install --no-audit --no-fund)
fi

echo "=== post-merge: миграции ==="
poetry run python manage.py migrate --noinput

echo "=== post-merge: статика ==="
poetry run python manage.py collectstatic --noinput --clear

echo "=== post-merge: seed agent prompts ==="
poetry run python manage.py seed_agent_prompts

echo "=== post-merge: обновление бейджа тестов ==="
bash scripts/update-test-badge.sh || echo "WARNING: update-test-badge.sh вернул ненулевой код, пропускаем обновление бейджа" >&2

echo "=== post-merge: готово ==="
