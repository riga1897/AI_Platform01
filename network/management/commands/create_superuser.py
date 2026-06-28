"""
Management-команда для создания суперпользователя.

Читает учётные данные из AppSettings (pydantic-settings),
который автоматически подхватывает значения из .env и переменных окружения ОС.
Приоритет: аргументы CLI > переменные окружения ОС > .env файл.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandParser

from electronics_network.config import app_settings
from network.models import UserProfile


class Command(BaseCommand):
    """Команда для создания суперпользователя из конфигурации AppSettings."""

    help: str = "Создаёт суперпользователя из .env / переменных окружения"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--username",
            type=str,
            default=None,
            help="Имя пользователя (по умолчанию DJANGO_SUPERUSER_USERNAME из .env)",
        )
        parser.add_argument(
            "--email",
            type=str,
            default=None,
            help="Email (по умолчанию DJANGO_SUPERUSER_EMAIL из .env)",
        )
        parser.add_argument(
            "--password",
            type=str,
            default=None,
            help="Пароль (по умолчанию DJANGO_SUPERUSER_PASSWORD из .env)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        username: str = options["username"] or app_settings.django_superuser_username
        email: str = options["email"] or app_settings.django_superuser_email
        password: str = options["password"] or app_settings.django_superuser_password

        if not username or not password:
            self.stdout.write(
                self.style.WARNING(
                    "DJANGO_SUPERUSER_USERNAME или DJANGO_SUPERUSER_PASSWORD не заданы — пропускаю создание суперпользователя."
                )
            )
            return

        user = User.objects.filter(username=username).first()
        if user is not None:
            updated_fields: list[str] = []
            if email and user.email != email:
                user.email = email
                updated_fields.append("email")
            if not user.check_password(password):
                user.set_password(password)
                updated_fields.append("password")
            if not user.is_superuser or not user.is_staff:
                user.is_superuser = True
                user.is_staff = True
                updated_fields.append("права суперпользователя")
            if updated_fields:
                user.save()
                self.stdout.write(
                    self.style.SUCCESS(f'Суперпользователь "{username}" обновлён ({", ".join(updated_fields)}).')
                )
            else:
                self.stdout.write(self.style.WARNING(f'Суперпользователь "{username}" уже существует — изменений нет.'))
            self._reset_dev_consent(user)
            return

        user = User.objects.create_superuser(
            username=username,
            email=email,
            password=password,
        )
        self._reset_dev_consent(user)
        self.stdout.write(self.style.SUCCESS(f'Суперпользователь "{username}" успешно создан.'))

    def _reset_dev_consent(self, user: User) -> None:
        """В dev/MVP сбрасывает согласие суперпользователя для повторяемого демо-сценария."""
        if app_settings.environment != "dev":
            return
        updated = UserProfile.objects.filter(user=user).update(consent_date=None)
        if updated:
            self.stdout.write(
                self.style.NOTICE(
                    f'Согласие 152-ФЗ сброшено для dev-суперпользователя "{user.username}".'
                )
            )
