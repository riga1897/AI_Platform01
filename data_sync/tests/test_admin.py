"""
Тесты admin-классов ImportJobAdmin и ExportJobAdmin.
"""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite

from data_sync.admin import ExportJobAdmin, ImportJobAdmin
from data_sync.models import ExportJob, ImportJob


class MockRequest:
    pass


@pytest.mark.django_db
class TestImportJobAdmin:
    def setup_method(self):
        self.site = AdminSite()
        self.admin = ImportJobAdmin(ImportJob, self.site)

    def test_has_add_permission_returns_false(self):
        assert self.admin.has_add_permission(MockRequest()) is False

    def test_list_display_contains_expected_fields(self):
        assert "model_name" in self.admin.list_display
        assert "status" in self.admin.list_display


@pytest.mark.django_db
class TestExportJobAdmin:
    def setup_method(self):
        self.site = AdminSite()
        self.admin = ExportJobAdmin(ExportJob, self.site)

    def test_has_add_permission_returns_false(self):
        assert self.admin.has_add_permission(MockRequest()) is False

    def test_list_display_contains_expected_fields(self):
        assert "model_name" in self.admin.list_display
        assert "status" in self.admin.list_display
