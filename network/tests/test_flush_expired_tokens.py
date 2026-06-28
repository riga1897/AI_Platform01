"""
Тесты management-команды flush_expired_tokens и Celery Beat расписания.

Проверяют:
- удаление устаревших OutstandingToken (expires_at < now);
- каскадное удаление связанных BlacklistedToken;
- сохранение действующих токенов (expires_at >= now);
- корректный вывод в stdout;
- идемпотентность (повторный запуск на пустых данных не падает);
- регистрацию периодической задачи в CELERY_BEAT_SCHEDULE с ожидаемым расписанием.
"""

from __future__ import annotations

from datetime import timedelta
from io import StringIO

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken


def _make_outstanding(user: User, *, delta: timedelta) -> OutstandingToken:
    """Создаёт OutstandingToken с expires_at = now() + delta."""
    from rest_framework_simplejwt.tokens import RefreshToken

    token = RefreshToken.for_user(user)
    jti = str(token["jti"])
    expires_at = timezone.now() + delta

    obj, _ = OutstandingToken.objects.update_or_create(
        jti=jti,
        defaults={
            "user": user,
            "token": str(token),
            "created_at": timezone.now(),
            "expires_at": expires_at,
        },
    )
    return obj


@pytest.mark.django_db
class TestFlushExpiredTokensCommand:
    """Тесты команды flush_expired_tokens."""

    def _run(self) -> str:
        out = StringIO()
        call_command("flush_expired_tokens", stdout=out)
        return out.getvalue()

    def test_removes_expired_outstanding_token(self) -> None:
        """Токен с expires_at в прошлом должен быть удалён."""
        user = User.objects.create_user(username="u1", password="pass")
        expired = _make_outstanding(user, delta=timedelta(days=-1))

        self._run()

        assert not OutstandingToken.objects.filter(pk=expired.pk).exists()

    def test_retains_valid_outstanding_token(self) -> None:
        """Токен с expires_at в будущем должен быть сохранён."""
        user = User.objects.create_user(username="u2", password="pass")
        valid = _make_outstanding(user, delta=timedelta(days=7))

        self._run()

        assert OutstandingToken.objects.filter(pk=valid.pk).exists()

    def test_removes_only_expired_when_mixed(self) -> None:
        """При смешанных токенах удаляются только устаревшие."""
        user = User.objects.create_user(username="u3", password="pass")
        expired = _make_outstanding(user, delta=timedelta(days=-1))
        valid = _make_outstanding(user, delta=timedelta(days=7))

        self._run()

        assert not OutstandingToken.objects.filter(pk=expired.pk).exists()
        assert OutstandingToken.objects.filter(pk=valid.pk).exists()

    def test_cascades_to_blacklisted_token(self) -> None:
        """Удаление OutstandingToken каскадно удаляет связанный BlacklistedToken."""
        user = User.objects.create_user(username="u4", password="pass")
        expired = _make_outstanding(user, delta=timedelta(days=-1))
        blacklisted = BlacklistedToken.objects.create(token=expired)

        self._run()

        assert not OutstandingToken.objects.filter(pk=expired.pk).exists()
        assert not BlacklistedToken.objects.filter(pk=blacklisted.pk).exists()

    def test_does_not_delete_blacklisted_token_for_valid_token(self) -> None:
        """BlacklistedToken действующего токена должен оставаться в базе."""
        user = User.objects.create_user(username="u5", password="pass")
        valid = _make_outstanding(user, delta=timedelta(days=7))
        blacklisted = BlacklistedToken.objects.create(token=valid)

        self._run()

        assert OutstandingToken.objects.filter(pk=valid.pk).exists()
        assert BlacklistedToken.objects.filter(pk=blacklisted.pk).exists()

    def test_output_contains_deleted_counts(self) -> None:
        """Вывод команды содержит количество удалённых токенов."""
        user = User.objects.create_user(username="u6", password="pass")
        _make_outstanding(user, delta=timedelta(days=-1))

        output = self._run()

        assert "1" in output
        assert "OutstandingToken" in output

    def test_idempotent_on_empty_db(self) -> None:
        """Команда не падает на пустой базе."""
        output = self._run()
        assert "Done." in output

    def test_idempotent_on_second_run(self) -> None:
        """Повторный запуск после удаления всех устаревших токенов корректен."""
        user = User.objects.create_user(username="u7", password="pass")
        _make_outstanding(user, delta=timedelta(days=-1))

        self._run()
        output = self._run()

        assert "Done." in output
        assert "0" in output


class TestFlushExpiredTokensBeatSchedule:
    """Тесты регистрации периодической задачи в CELERY_BEAT_SCHEDULE."""

    _ENTRY_NAME = "flush-expired-tokens-daily"
    _TASK_NAME = "network.tasks.flush_expired_tokens_task"
    _EXPECTED_INTERVAL_SECONDS = 86400

    def _get_schedule(self) -> dict:
        from django.conf import settings

        return settings.CELERY_BEAT_SCHEDULE

    def test_entry_is_registered(self) -> None:
        """Запись flush-expired-tokens-daily присутствует в CELERY_BEAT_SCHEDULE."""
        assert self._ENTRY_NAME in self._get_schedule(), (
            f"'{self._ENTRY_NAME}' не найдена в CELERY_BEAT_SCHEDULE"
        )

    def test_entry_points_to_correct_task(self) -> None:
        """Запись ссылается на задачу network.tasks.flush_expired_tokens_task."""
        entry = self._get_schedule()[self._ENTRY_NAME]
        assert entry["task"] == self._TASK_NAME, (
            f"Ожидалось task='{self._TASK_NAME}', получено '{entry['task']}'"
        )

    def test_entry_schedule_is_one_day(self) -> None:
        """Интервал выполнения равен 86400 секундам (один раз в сутки)."""
        entry = self._get_schedule()[self._ENTRY_NAME]
        schedule = entry["schedule"]
        assert schedule == self._EXPECTED_INTERVAL_SECONDS, (
            f"Ожидался интервал {self._EXPECTED_INTERVAL_SECONDS} сек, получено {schedule!r}"
        )

    def test_entry_has_expires_option(self) -> None:
        """Опция expires не превышает интервал задачи (защита от перекрытия)."""
        entry = self._get_schedule()[self._ENTRY_NAME]
        expires = entry.get("options", {}).get("expires", None)
        if expires is not None:
            assert expires < self._EXPECTED_INTERVAL_SECONDS, (
                f"expires ({expires}) должен быть меньше интервала ({self._EXPECTED_INTERVAL_SECONDS})"
            )
