"""
Management-команда для удаления устаревших JWT-токенов из базы данных.

Удаляет строки OutstandingToken (и каскадно BlacklistedToken), у которых
expires_at < now(). Такие токены уже не могут быть использованы для
аутентификации независимо от их наличия в чёрном списке.

Команда идемпотентна — безопасно запускать несколько раз и по расписанию
(cron, Celery Beat).

Пример cron-записи (раз в сутки в 03:00):
    0 3 * * * /path/to/venv/bin/python manage.py flush_expired_tokens
"""

from __future__ import annotations

import logging
from typing import Any

from django.core.management.base import BaseCommand
from django.utils import timezone

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """Удаляет устаревшие JWT-токены из базы данных."""

    help = (
        "Delete OutstandingToken (and cascading BlacklistedToken) rows "
        "where expires_at < now(). Safe to run from cron or Celery Beat."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
        except ImportError:
            self.stderr.write(
                self.style.ERROR(
                    "rest_framework_simplejwt.token_blacklist is not installed. "
                    "Add it to INSTALLED_APPS."
                )
            )
            return

        now = timezone.now()
        deleted, breakdown = OutstandingToken.objects.filter(expires_at__lt=now).delete()

        outstanding_deleted = breakdown.get(
            "token_blacklist.OutstandingToken", 0
        )
        blacklisted_deleted = breakdown.get(
            "token_blacklist.BlacklistedToken", 0
        )

        logger.info(
            "flush_expired_tokens: deleted %d OutstandingToken, %d BlacklistedToken",
            outstanding_deleted,
            blacklisted_deleted,
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Deleted {outstanding_deleted} expired OutstandingToken "
                f"(+ {blacklisted_deleted} BlacklistedToken via cascade)."
            )
        )
