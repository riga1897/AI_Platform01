"""
Тесты AdminPriceTierChangeLogAdmin — защита от записи в журнал аудита ценовых тиров.

Проверяет, что PriceTierChangeLogAdmin настроен только на чтение:
  - has_add_permission всегда False
  - has_change_permission всегда False
  - has_delete_permission всегда False
  - list_display, list_filter, search_fields содержат нужные поля
"""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory

from network.admin import PriceTierChangeLogAdmin
from network.models import PriceTierChangeLog
from network.tests.factories import UserFactory


@pytest.mark.django_db
class TestPriceTierChangeLogAdminPermissions:
    """PriceTierChangeLogAdmin: has_add/change/delete_permission всегда False."""

    def setup_method(self) -> None:
        self.site = AdminSite()
        self.admin_obj = PriceTierChangeLogAdmin(PriceTierChangeLog, self.site)
        self.factory = RequestFactory()

    def _req(self) -> object:
        user = UserFactory(is_staff=True)
        req = self.factory.get("/admin/")
        req.user = user  # type: ignore[assignment]
        return req

    def test_has_add_permission_false(self) -> None:
        """Создание записей в журнале тиров через admin запрещено."""
        assert self.admin_obj.has_add_permission(self._req()) is False  # type: ignore[arg-type]

    def test_has_change_permission_false(self) -> None:
        """Изменение записей в журнале тиров через admin запрещено."""
        assert self.admin_obj.has_change_permission(self._req()) is False  # type: ignore[arg-type]

    def test_has_delete_permission_false(self) -> None:
        """Удаление записей из журнала тиров через admin запрещено."""
        assert self.admin_obj.has_delete_permission(self._req()) is False  # type: ignore[arg-type]


class TestPriceTierChangeLogAdminConfig:
    """PriceTierChangeLogAdmin: проверка конфигурации list_display, list_filter, search_fields."""

    def setup_method(self) -> None:
        self.site = AdminSite()
        self.admin_obj = PriceTierChangeLogAdmin(PriceTierChangeLog, self.site)

    def test_list_display_contains_required_fields(self) -> None:
        """list_display содержит все обязательные поля аудит-лога."""
        required = ["organization", "old_tier", "new_tier", "changed_by", "changed_at"]
        for field in required:
            assert field in self.admin_obj.list_display, f"Поле '{field}' отсутствует в list_display"

    def test_list_filter_contains_old_tier(self) -> None:
        """list_filter содержит old_tier."""
        assert "old_tier" in self.admin_obj.list_filter

    def test_list_filter_contains_new_tier(self) -> None:
        """list_filter содержит new_tier."""
        assert "new_tier" in self.admin_obj.list_filter

    def test_search_fields_contains_organization_name(self) -> None:
        """search_fields содержит organization__name для поиска по имени организации."""
        assert "organization__name" in self.admin_obj.search_fields
