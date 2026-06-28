"""
Management-команда для создания отсутствующих профилей пользователей.

Создаёт UserProfile для каждого User, у которого его нет.
Тип аккаунта: ADMIN для is_staff-пользователей, CUSTOMER для остальных.
Команда идемпотентна — безопасно запускать несколько раз.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from network.models import UserProfile

logger = logging.getLogger(__name__)

User = get_user_model()


class Command(BaseCommand):
    """Создаёт UserProfile для пользователей, у которых его нет."""

    help = "Creates a missing UserProfile for every User that does not have one"

    def handle(self, *args: Any, **options: Any) -> None:
        users_without_profile = User.objects.filter(profile__isnull=True)
        total_users = User.objects.count()
        already_present = total_users - users_without_profile.count()

        created_count = 0
        failed_ids: list[int] = []

        for user in users_without_profile.iterator():
            account_type = (
                UserProfile.AccountType.ADMIN
                if user.is_staff
                else UserProfile.AccountType.CUSTOMER
            )
            try:
                UserProfile.objects.create(user=user, account_type=account_type)
                created_count += 1
            except Exception as exc:
                failed_ids.append(user.pk)
                logger.error(
                    "Failed to create profile for user pk=%s username=%r: %s",
                    user.pk,
                    user.get_username(),
                    exc,
                )
                self.stderr.write(
                    self.style.ERROR(
                        f"Failed to create profile for user pk={user.pk} "
                        f"username={user.get_username()!r}: {exc}"
                    )
                )

        summary = (
            f"Done. Profiles created: {created_count}. "
            f"Already present: {already_present}. "
            f"Failed: {len(failed_ids)}."
        )

        if failed_ids:
            summary += f" Failed user IDs: {failed_ids}."
            self.stderr.write(self.style.ERROR(summary))
        else:
            self.stdout.write(self.style.SUCCESS(summary))

        if failed_ids:
            sys.exit(1)
