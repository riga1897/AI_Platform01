"""
Тесты management-команд приложения network.

Проверяют команды создания суперпользователя, загрузки демо-данных
и восстановления отсутствующих профилей (create_missing_profiles).
"""

from __future__ import annotations

from io import StringIO
from unittest.mock import MagicMock, PropertyMock, patch

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django_otp.plugins.otp_totp.models import TOTPDevice

from network.models import (
    Category,
    Inventory,
    NetworkNode,
    Order,
    OrderItem,
    Organization,
    Product,
    ReturnRequest,
    StockMovement,
    UserProfile,
)

EXPECTED_DEMO_COUNTS: dict[str, int] = {
    "categories": 28,
    "network_nodes": 10,
    "products": 300,
    "inventory": 4,
    "stock_movements": 6,
    "orders": 10,
    "order_items": 17,
    "return_requests": 3,
}


def _actual_demo_counts() -> dict[str, int]:
    """Возвращает фактические количества сущностей в БД."""
    return {
        "categories": Category.objects.count(),
        "network_nodes": NetworkNode.objects.count(),
        "products": Product.objects.count(),
        "inventory": Inventory.objects.count(),
        "stock_movements": StockMovement.objects.count(),
        "orders": Order.objects.count(),
        "order_items": OrderItem.objects.count(),
        "return_requests": ReturnRequest.objects.count(),
    }


@pytest.mark.django_db
class TestCreateSuperuserCommand:
    """Тесты команды create_superuser."""

    def test_create_superuser(self) -> None:
        """Тест создания суперпользователя."""
        out = StringIO()
        call_command(
            "create_superuser",
            "--username=testadmin",
            "--email=testadmin@test.com",
            "--password=testpass",
            stdout=out,
        )
        assert User.objects.filter(username="testadmin").exists()
        assert "успешно создан" in out.getvalue()

    def test_create_superuser_already_exists(self) -> None:
        """Тест: существующий суперпользователь обновляется (не падает)."""
        User.objects.create_superuser(
            username="existingadmin",
            email="existing@test.com",
            password="pass",
        )
        out = StringIO()
        call_command(
            "create_superuser",
            "--username=existingadmin",
            stdout=out,
        )
        assert "обновлён" in out.getvalue()

    def test_create_superuser_promote_non_admin(self) -> None:
        """Тест: существующий пользователь без прав суперпользователя — повышается."""
        user = User.objects.create_user(
            username="regularuser",
            email="regular@test.com",
            password="pass",
        )
        assert not user.is_superuser
        assert not user.is_staff
        out = StringIO()
        call_command(
            "create_superuser",
            "--username=regularuser",
            "--email=regular@test.com",
            "--password=pass",
            stdout=out,
        )
        user.refresh_from_db()
        assert user.is_superuser
        assert user.is_staff
        assert "обновлён" in out.getvalue()

    def test_create_superuser_no_changes_needed(self) -> None:
        """Тест: суперпользователь с актуальными данными — вывод «изменений нет»."""
        User.objects.create_superuser(
            username="completedadmin",
            email="completed@test.com",
            password="correctpass",
        )
        out = StringIO()
        call_command(
            "create_superuser",
            "--username=completedadmin",
            "--email=completed@test.com",
            "--password=correctpass",
            stdout=out,
        )
        assert "изменений нет" in out.getvalue()

    def test_create_superuser_default_values(self) -> None:
        """Тест создания суперпользователя из переменных окружения."""
        out = StringIO()
        call_command(
            "create_superuser",
            "--username=envadmin",
            "--password=envpass",
            stdout=out,
        )
        assert User.objects.filter(username="envadmin").exists()

    def test_create_superuser_missing_credentials(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Тест: при отсутствии username и password команда выводит WARNING и пропускает."""
        from electronics_network import config

        monkeypatch.setattr(config.app_settings, "django_superuser_username", "")
        monkeypatch.setattr(config.app_settings, "django_superuser_password", "")
        out = StringIO()
        err = StringIO()
        call_command("create_superuser", stdout=out, stderr=err)
        combined = out.getvalue() + err.getvalue()
        assert "не заданы" in combined or "пропускаю" in combined, (
            f"Ожидалось предупреждение о пропуске, stdout='{out.getvalue()}', stderr='{err.getvalue()}'"
        )
        assert not User.objects.filter(username="").exists()


@pytest.mark.django_db
class TestLoadDemoDataCommand:
    """Тесты команды load_demo_data."""

    def test_load_demo_data(self) -> None:
        """Тест загрузки демо-данных: создаются все ожидаемые сущности."""
        out = StringIO()
        call_command("load_demo_data", stdout=out)
        assert "успешно загружены" in out.getvalue()
        assert _actual_demo_counts() == EXPECTED_DEMO_COUNTS

    def test_load_demo_data_prints_credentials_summary(self) -> None:
        """После загрузки команда выводит сводку учётных данных демо-пользователей."""
        out = StringIO()
        call_command("load_demo_data", stdout=out)
        output = out.getvalue()

        assert "ДЕМО-УЧЁТНЫЕ ДАННЫЕ" in output
        assert "demo_b2b_alfa" in output
        assert "demo_b2b_beta" in output
        assert "demo_customer" in output
        assert "demo_employee" in output
        assert "demo_admin" in output
        assert "demo-password-123" in output
        assert "production" in output

    def test_load_demo_data_products_have_category(self) -> None:
        """Тест: после первого запуска у всех продуктов есть категория."""
        call_command("load_demo_data", stdout=StringIO())
        assert Product.objects.filter(category=None).count() == 0

    def test_load_demo_data_idempotent(self) -> None:
        """Тест: повторный запуск без --reset не дублирует и не теряет данные.

        После добавления флагов безопасности повторный запуск без --reset просто
        пропускается (см. test_load_demo_data_skips_when_data_exists), поэтому
        счётчики и связи продуктов с категориями должны остаться корректными.
        """
        call_command("load_demo_data", stdout=StringIO())
        first_run_counts = _actual_demo_counts()

        call_command("load_demo_data", stdout=StringIO())
        second_run_counts = _actual_demo_counts()

        assert first_run_counts == EXPECTED_DEMO_COUNTS, (
            f"Количества после первого запуска не совпадают с ожидаемыми: {first_run_counts}"
        )
        assert second_run_counts == EXPECTED_DEMO_COUNTS, (
            f"Количества после второго запуска не совпадают с ожидаемыми: {second_run_counts}"
        )
        assert Product.objects.filter(category=None).count() == 0, (
            "Найдены продукты без категории после повторного запуска load_demo_data"
        )

    def test_load_demo_data_skips_when_data_exists(self) -> None:
        """Без --reset повторный запуск не трогает существующие данные."""
        call_command("load_demo_data", stdout=StringIO())
        # Меняем существующую запись, чтобы убедиться, что она не пересоздаётся
        node = NetworkNode.objects.first()
        assert node is not None
        node.name = "Реальные данные клиента"
        node.save()
        original_count = NetworkNode.objects.count()

        out = StringIO()
        call_command("load_demo_data", stdout=out)

        assert "пропущена" in out.getvalue()
        assert NetworkNode.objects.count() == original_count
        assert NetworkNode.objects.filter(name="Реальные данные клиента").exists()

    def test_load_demo_data_reset_recreates(self) -> None:
        """Флаг --reset с --no-input удаляет существующие данные и создаёт заново."""
        call_command("load_demo_data", stdout=StringIO())
        node = NetworkNode.objects.first()
        assert node is not None
        node.name = "Реальные данные клиента"
        node.save()

        out = StringIO()
        call_command("load_demo_data", "--reset", "--no-input", stdout=out)

        assert "успешно загружены" in out.getvalue()
        assert _actual_demo_counts() == EXPECTED_DEMO_COUNTS
        assert not NetworkNode.objects.filter(name="Реальные данные клиента").exists()

    def test_load_demo_data_reset_requires_confirmation(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """В интерактивном режиме --reset требует ввода 'yes'."""
        call_command("load_demo_data", stdout=StringIO())
        original_count = NetworkNode.objects.count()

        # Отказ — операция отменена, данные сохранены
        monkeypatch.setattr("builtins.input", lambda _prompt="": "no")
        with pytest.raises(CommandError):
            call_command("load_demo_data", "--reset", stdout=StringIO())
        assert NetworkNode.objects.count() == original_count

        # Подтверждение — данные пересоздаются
        monkeypatch.setattr("builtins.input", lambda _prompt="": "yes")
        call_command("load_demo_data", "--reset", stdout=StringIO())
        assert _actual_demo_counts() == EXPECTED_DEMO_COUNTS

    def test_load_demo_data_dry_run_empty_db(self) -> None:
        """--dry-run на пустой базе показывает план, но ничего не создаёт."""
        out = StringIO()
        call_command("load_demo_data", "--dry-run", stdout=out)
        output = out.getvalue()
        assert "dry-run" in output.lower()
        assert "Было бы создано" in output
        assert NetworkNode.objects.count() == 0
        assert Product.objects.count() == 0
        assert Category.objects.count() == 0

    def test_load_demo_data_dry_run_with_existing_data(self) -> None:
        """--dry-run с существующими данными показывает, что было бы пропущено."""
        call_command("load_demo_data", stdout=StringIO())
        snapshot = _actual_demo_counts()

        out = StringIO()
        call_command("load_demo_data", "--dry-run", stdout=out)
        output = out.getvalue()

        assert "dry-run" in output.lower()
        assert "пропущена" in output
        assert _actual_demo_counts() == snapshot

    def test_load_demo_data_dry_run_reset_shows_deletion_plan(self) -> None:
        """--dry-run --reset показывает, что было бы удалено, но ничего не удаляет."""
        call_command("load_demo_data", stdout=StringIO())
        snapshot = _actual_demo_counts()

        out = StringIO()
        call_command("load_demo_data", "--reset", "--dry-run", stdout=out)
        output = out.getvalue()

        assert "Было бы удалено" in output
        assert "Было бы создано" in output
        assert _actual_demo_counts() == snapshot

    def test_load_demo_data_creates_three_organizations_with_expected_inns(self) -> None:
        """После загрузки существуют ровно 3 демо-организации с ожидаемыми ИНН."""
        from network.management.commands.load_demo_data import DEMO_ORGANIZATION_INNS

        call_command("load_demo_data", stdout=StringIO())

        assert Organization.objects.count() == 3
        for inn in DEMO_ORGANIZATION_INNS:
            assert Organization.objects.filter(inn=inn).exists(), (
                f"Организация с ИНН {inn} не найдена в базе после загрузки демо-данных"
            )

    def test_load_demo_data_b2b_user_linked_to_organization(self) -> None:
        """После загрузки хотя бы один пользователь имеет account_type=B2B и непустой organization FK."""
        call_command("load_demo_data", stdout=StringIO())

        b2b_profiles = UserProfile.objects.filter(account_type=UserProfile.AccountType.B2B)
        assert b2b_profiles.exists(), "Не найдено ни одного профиля с account_type=B2B"

        linked = b2b_profiles.filter(organization__isnull=False)
        assert linked.exists(), (
            "Ни один B2B-профиль не привязан к организации (organization=None)"
        )

    def test_load_demo_data_no_duplicate_organizations_or_users_on_second_run(self) -> None:
        """Повторный запуск с --reset --no-input не дублирует демо-организации и демо-пользователей."""
        from network.management.commands.load_demo_data import (
            DEMO_ORGANIZATION_INNS,
            DEMO_USERNAMES,
        )

        call_command("load_demo_data", stdout=StringIO())
        call_command("load_demo_data", "--reset", "--no-input", stdout=StringIO())

        assert Organization.objects.filter(inn__in=DEMO_ORGANIZATION_INNS).count() == len(
            DEMO_ORGANIZATION_INNS
        ), "Обнаружены дублирующиеся демо-организации после повторного запуска с --reset"

        assert User.objects.filter(username__in=DEMO_USERNAMES).count() == len(
            DEMO_USERNAMES
        ), "Обнаружены дублирующиеся демо-пользователи после повторного запуска с --reset"

    def test_load_demo_data_role_counts(self) -> None:
        """После загрузки присутствует ровно 2 B2B, 1 CUSTOMER, 1 EMPLOYEE, 1 ADMIN профиля."""
        call_command("load_demo_data", stdout=StringIO())

        assert UserProfile.objects.filter(account_type=UserProfile.AccountType.B2B).count() == 2, (
            "Ожидалось ровно 2 B2B-профиля"
        )
        assert UserProfile.objects.filter(account_type=UserProfile.AccountType.CUSTOMER).count() == 1, (
            "Ожидалось ровно 1 CUSTOMER-профиль"
        )
        assert UserProfile.objects.filter(account_type=UserProfile.AccountType.EMPLOYEE).count() == 1, (
            "Ожидалось ровно 1 EMPLOYEE-профиль"
        )
        assert UserProfile.objects.filter(account_type=UserProfile.AccountType.ADMIN).count() == 1, (
            "Ожидалось ровно 1 ADMIN-профиль"
        )

    def test_load_demo_data_employee_has_node(self) -> None:
        """После загрузки ровно один EMPLOYEE-профиль имеет непустой FK node."""
        call_command("load_demo_data", stdout=StringIO())

        employee_profiles = UserProfile.objects.filter(account_type=UserProfile.AccountType.EMPLOYEE)
        assert employee_profiles.count() == 1, "Ожидался ровно 1 EMPLOYEE-профиль"
        assert employee_profiles.filter(node__isnull=False).count() == 1, (
            "EMPLOYEE-профиль не привязан к узлу сети (node=None)"
        )

    def test_load_demo_data_admin_user_is_staff(self) -> None:
        """После загрузки ровно один ADMIN-профиль имеет user.is_staff=True."""
        call_command("load_demo_data", stdout=StringIO())

        admin_profiles = UserProfile.objects.filter(account_type=UserProfile.AccountType.ADMIN)
        assert admin_profiles.count() == 1, "Ожидался ровно 1 ADMIN-профиль"
        assert admin_profiles.filter(user__is_staff=True).count() == 1, (
            "ADMIN-профиль не имеет user.is_staff=True"
        )

    def test_load_demo_data_customer_has_no_organization(self) -> None:
        """После загрузки ровно один CUSTOMER-профиль имеет organization=None."""
        call_command("load_demo_data", stdout=StringIO())

        customer_profiles = UserProfile.objects.filter(account_type=UserProfile.AccountType.CUSTOMER)
        assert customer_profiles.count() == 1, "Ожидался ровно 1 CUSTOMER-профиль"
        assert customer_profiles.filter(organization__isnull=True).count() == 1, (
            "CUSTOMER-профиль неожиданно привязан к организации (organization не None)"
        )

    def test_load_demo_data_2fa_users_have_one_confirmed_totp_device(self) -> None:
        """После загрузки demo_b2b_alfa, demo_b2b_beta и demo_employee имеют ровно одно подтверждённое TOTPDevice."""
        call_command("load_demo_data", stdout=StringIO())

        two_fa_usernames = ("demo_b2b_alfa", "demo_b2b_beta", "demo_employee")
        for username in two_fa_usernames:
            user = User.objects.get(username=username)
            confirmed_devices = TOTPDevice.objects.filter(user=user, confirmed=True)
            assert confirmed_devices.count() == 1, (
                f"Ожидалось ровно одно подтверждённое TOTPDevice для {username}, "
                f"найдено: {confirmed_devices.count()}"
            )

    def test_load_demo_data_2fa_profiles_have_flag_enabled(self) -> None:
        """После загрузки профили demo_b2b_alfa, demo_b2b_beta и demo_employee имеют two_factor_enabled=True."""
        call_command("load_demo_data", stdout=StringIO())

        two_fa_usernames = ("demo_b2b_alfa", "demo_b2b_beta", "demo_employee")
        for username in two_fa_usernames:
            user = User.objects.get(username=username)
            profile = UserProfile.objects.get(user=user)
            assert profile.two_factor_enabled is True, (
                f"Ожидалось two_factor_enabled=True для {username}, "
                f"получено: {profile.two_factor_enabled}"
            )

    def test_load_demo_data_reset_no_duplicate_totp_devices(self) -> None:
        """После --reset --no-input у demo_b2b_alfa, demo_b2b_beta и demo_employee ровно одно подтверждённое TOTPDevice."""
        call_command("load_demo_data", stdout=StringIO())
        call_command("load_demo_data", "--reset", "--no-input", stdout=StringIO())

        two_fa_usernames = ("demo_b2b_alfa", "demo_b2b_beta", "demo_employee")
        for username in two_fa_usernames:
            user = User.objects.get(username=username)
            confirmed_devices = TOTPDevice.objects.filter(user=user, confirmed=True)
            assert confirmed_devices.count() == 1, (
                f"После --reset ожидалось ровно одно подтверждённое TOTPDevice для {username}, "
                f"найдено: {confirmed_devices.count()} (возможно, дубликаты)"
            )

    def test_load_demo_data_dry_run_does_not_create_users(self) -> None:
        """--dry-run не создаёт ни одного демо-пользователя."""
        from network.management.commands.load_demo_data import DEMO_USERNAMES

        call_command("load_demo_data", "--dry-run", stdout=StringIO())

        assert User.objects.filter(username__in=DEMO_USERNAMES).count() == 0, (
            "После --dry-run не должно быть ни одного демо-пользователя в базе"
        )

    def test_load_demo_data_dry_run_mentions_2fa_preenabling(self) -> None:
        """--dry-run сообщает о том, что 2FA была бы предварительно включена для 3 пользователей."""
        out = StringIO()
        call_command("load_demo_data", "--dry-run", stdout=out)
        output = out.getvalue()

        assert "предварительно включена 2FA (TOTP)" in output, (
            "Ожидалась фраза 'предварительно включена 2FA (TOTP)' в выводе --dry-run, но её нет"
        )
        for username in ("demo_b2b_alfa", "demo_b2b_beta", "demo_employee"):
            assert username in output, (
                f"Ожидалось упоминание пользователя '{username}' в строке 2FA вывода --dry-run"
            )

    def test_load_demo_data_dry_run_does_not_create_totp_devices(self) -> None:
        """--dry-run на пустой базе не создаёт ни одного TOTPDevice."""
        call_command("load_demo_data", "--dry-run", stdout=StringIO())

        assert TOTPDevice.objects.count() == 0, (
            f"После --dry-run не должно быть ни одного TOTPDevice в базе, "
            f"найдено: {TOTPDevice.objects.count()}"
        )

    def test_load_demo_data_reset_recreates_users_with_correct_types(self) -> None:
        """После --reset --no-input пользователи пересозданы с правильными account_type."""
        call_command("load_demo_data", stdout=StringIO())
        call_command("load_demo_data", "--reset", "--no-input", stdout=StringIO())

        assert UserProfile.objects.filter(account_type=UserProfile.AccountType.B2B).count() == 2, (
            "После --reset ожидалось ровно 2 B2B-профиля"
        )
        assert UserProfile.objects.filter(account_type=UserProfile.AccountType.CUSTOMER).count() == 1, (
            "После --reset ожидалось ровно 1 CUSTOMER-профиль"
        )
        assert UserProfile.objects.filter(account_type=UserProfile.AccountType.EMPLOYEE).count() == 1, (
            "После --reset ожидалось ровно 1 EMPLOYEE-профиль"
        )
        assert UserProfile.objects.filter(account_type=UserProfile.AccountType.ADMIN).count() == 1, (
            "После --reset ожидалось ровно 1 ADMIN-профиль"
        )


@pytest.mark.django_db
class TestCreateMissingProfilesCommand:
    """Тесты команды create_missing_profiles."""

    def _run_command(self) -> str:
        """Запускает команду и возвращает stdout."""
        out = StringIO()
        call_command("create_missing_profiles", stdout=out)
        return out.getvalue()

    def test_no_missing_profiles_reports_zero_created(self) -> None:
        """Если у всех пользователей уже есть профили — команда создаёт 0 и сообщает об этом."""
        user1 = User.objects.create_user(username="u1", password="pass")
        user2 = User.objects.create_user(username="u2", password="pass")
        assert UserProfile.objects.filter(user__in=[user1, user2]).count() == 2

        output = self._run_command()

        assert "Profiles created: 0" in output
        assert "Already present: 2" in output

    def test_creates_profiles_for_users_without_them(self) -> None:
        """Команда создаёт профили для пользователей, у которых их нет."""
        user1 = User.objects.create_user(username="u1", password="pass", is_staff=False)
        user2 = User.objects.create_user(username="u2", password="pass", is_staff=True)
        UserProfile.objects.filter(user__in=[user1, user2]).delete()

        assert UserProfile.objects.filter(user__in=[user1, user2]).count() == 0

        output = self._run_command()

        assert "Profiles created: 2" in output
        assert UserProfile.objects.filter(user=user1).exists()
        assert UserProfile.objects.filter(user=user2).exists()

    def test_correct_account_type_for_staff_user(self) -> None:
        """is_staff=True → account_type=ADMIN после запуска команды."""
        staff_user = User.objects.create_user(username="staffuser", password="pass", is_staff=True)
        UserProfile.objects.filter(user=staff_user).delete()

        self._run_command()

        profile = UserProfile.objects.get(user=staff_user)
        assert profile.account_type == UserProfile.AccountType.ADMIN

    def test_correct_account_type_for_regular_user(self) -> None:
        """is_staff=False → account_type=CUSTOMER после запуска команды."""
        regular_user = User.objects.create_user(username="regularuser", password="pass", is_staff=False)
        UserProfile.objects.filter(user=regular_user).delete()

        self._run_command()

        profile = UserProfile.objects.get(user=regular_user)
        assert profile.account_type == UserProfile.AccountType.CUSTOMER

    def test_command_is_idempotent(self) -> None:
        """Повторный запуск команды не создаёт дублирующих профилей."""
        user = User.objects.create_user(username="u1", password="pass", is_staff=False)
        UserProfile.objects.filter(user=user).delete()

        first_output = self._run_command()
        assert "Profiles created: 1" in first_output

        second_output = self._run_command()
        assert "Profiles created: 0" in second_output
        assert "Already present: 1" in second_output
        assert UserProfile.objects.filter(user=user).count() == 1

    def test_failed_profile_creation_reports_user_pk_in_stderr(self) -> None:
        """Если создание профиля падает с исключением — pk пользователя попадает в stderr."""
        user = User.objects.create_user(username="failuser", password="pass")
        UserProfile.objects.filter(user=user).delete()

        out = StringIO()
        err = StringIO()
        with patch(
            "network.management.commands.create_missing_profiles.UserProfile.objects.create",
            side_effect=RuntimeError("db constraint"),
        ):
            with pytest.raises(SystemExit):
                call_command("create_missing_profiles", stdout=out, stderr=err)

        assert str(user.pk) in err.getvalue()

    def test_failed_profile_creation_exits_with_code_1(self) -> None:
        """Если хотя бы одно создание профиля упало — команда завершается с SystemExit(1)."""
        user = User.objects.create_user(username="failuser2", password="pass")
        UserProfile.objects.filter(user=user).delete()

        with patch(
            "network.management.commands.create_missing_profiles.UserProfile.objects.create",
            side_effect=RuntimeError("db constraint"),
        ):
            with pytest.raises(SystemExit) as exc_info:
                call_command("create_missing_profiles", stdout=StringIO(), stderr=StringIO())

        assert exc_info.value.code == 1

    def test_happy_path_reports_failed_zero(self) -> None:
        """Когда все профили созданы без ошибок — сводка содержит 'Failed: 0' и выход чистый."""
        user = User.objects.create_user(username="okuser", password="pass")
        UserProfile.objects.filter(user=user).delete()

        out = StringIO()
        err = StringIO()
        call_command("create_missing_profiles", stdout=out, stderr=err)

        assert "Failed: 0" in out.getvalue()
        assert err.getvalue() == ""


class TestEnsureBrokerTablesCommand:
    """Tests for the ensure_broker_tables management command."""

    def test_non_sqla_broker_prints_skip_and_succeeds(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Non-SQLAlchemy broker URL → prints 'skipping' message and exits without error."""
        from django.conf import settings as django_settings

        monkeypatch.setattr(django_settings, "CELERY_BROKER_URL", "redis://localhost:6379/0", raising=False)

        out = StringIO()
        call_command("ensure_broker_tables", stdout=out)

        assert "skipping" in out.getvalue().lower()

    def test_sqla_broker_succeeds_and_prints_ready(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """SQLAlchemy broker URL → command accesses chan.session and prints success."""
        from django.conf import settings as django_settings

        monkeypatch.setattr(django_settings, "CELERY_BROKER_URL", "sqla+sqlite:///test.db", raising=False)

        session_prop = PropertyMock(return_value=MagicMock())
        mock_channel = MagicMock(spec=[])
        type(mock_channel).session = session_prop

        mock_conn_instance = MagicMock()
        mock_conn_instance.__enter__ = MagicMock(return_value=mock_conn_instance)
        mock_conn_instance.__exit__ = MagicMock(return_value=False)
        mock_conn_instance.default_channel = mock_channel

        out = StringIO()
        with patch("kombu.Connection", return_value=mock_conn_instance):
            call_command("ensure_broker_tables", stdout=out)

        assert "ready" in out.getvalue().lower()
        session_prop.assert_called_once()

    def test_sqla_broker_connection_error_exits_with_code_1(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Connection error during SQLAlchemy broker setup → stderr message + SystemExit(1)."""
        from django.conf import settings as django_settings

        monkeypatch.setattr(django_settings, "CELERY_BROKER_URL", "sqla+sqlite:///test.db", raising=False)

        err = StringIO()
        with patch("kombu.Connection", side_effect=RuntimeError("connection refused")):
            with pytest.raises(SystemExit) as exc_info:
                call_command("ensure_broker_tables", stderr=err)

        assert exc_info.value.code == 1
        assert "failed" in err.getvalue().lower()
