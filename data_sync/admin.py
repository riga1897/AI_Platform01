"""
Регистрация ImportJob и ExportJob в Django admin для ручного мониторинга.
"""

from django.contrib import admin

from data_sync.models import ExportJob, ImportJob


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "model_name",
        "file_format",
        "import_mode",
        "status",
        "records_created",
        "records_updated",
        "records_failed",
        "created_at",
    )
    list_filter = ("status", "model_name", "file_format", "import_mode")
    readonly_fields = (
        "file_name",
        "model_name",
        "file_format",
        "import_mode",
        "status",
        "records_created",
        "records_updated",
        "records_failed",
        "errors",
        "created_at",
        "completed_at",
    )
    search_fields = ("file_name", "errors")
    ordering = ("-created_at",)

    def has_add_permission(self, request):  # type: ignore[override]
        return False


@admin.register(ExportJob)
class ExportJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "model_name",
        "file_format",
        "node_id_filter",
        "status",
        "records_exported",
        "created_at",
    )
    list_filter = ("status", "model_name", "file_format")
    readonly_fields = (
        "model_name",
        "file_format",
        "output_path",
        "node_id_filter",
        "status",
        "records_exported",
        "errors",
        "created_at",
        "completed_at",
    )
    ordering = ("-created_at",)

    def has_add_permission(self, request):  # type: ignore[override]
        return False
