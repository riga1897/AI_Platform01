#!/bin/sh
# =============================================================================
# EN Platform — Docker entrypoint
# Применяет миграции БД, при наличии переменных окружения создает суперпользователя,
# затем запускает переданную команду (например, gunicorn или celery worker).
# =============================================================================
set -e

python scripts/check_docker_runtime_env.py "$@"

echo "=== [entrypoint] Применяем миграции БД ==="
python manage.py migrate --noinput

echo "=== [entrypoint] Создаем суперпользователя, если заданы учетные данные ==="
if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
    python manage.py shell -c "
from django.contrib.auth import get_user_model
import os

U = get_user_model()
username = os.environ['DJANGO_SUPERUSER_USERNAME']
email    = os.environ.get('DJANGO_SUPERUSER_EMAIL', '')
password = os.environ['DJANGO_SUPERUSER_PASSWORD']

if not U.objects.filter(username=username).exists():
    U.objects.create_superuser(username, email, password)
    print(f'Суперпользователь \"{username}\" создан.')
else:
    print(f'Суперпользователь \"{username}\" уже существует — пропускаем.')
"
else
    echo "DJANGO_SUPERUSER_USERNAME или DJANGO_SUPERUSER_PASSWORD не заданы — пропускаем создание суперпользователя."
fi

echo "=== [entrypoint] Запускаем процесс: $* ==="
exec "$@"
