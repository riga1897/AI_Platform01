"""
Сериализаторы для REST API data_sync.

ImportJobSerializer     — read-only представление статуса ImportJob.
ImportJobCreateSerializer — валидация входных данных при создании задания импорта.
ExportJobSerializer     — read-only представление статуса ExportJob.
ExportJobCreateSerializer — валидация входных данных при создании задания экспорта.
"""

from __future__ import annotations

from rest_framework import serializers

from data_sync.models import ExportJob, ImportJob

VALID_MODELS = ("nodes", "products")
VALID_FORMATS = ("csv", "json", "xlsx")
VALID_MODES = ("insert_only", "upsert", "replace")


class ImportJobSerializer(serializers.ModelSerializer):
    """Сериализатор для чтения статуса ImportJob."""

    class Meta:
        model = ImportJob
        fields = [
            "id",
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
        ]
        read_only_fields = fields


class ImportJobCreateSerializer(serializers.Serializer):
    """Сериализатор для запуска задания импорта (multipart/form-data)."""

    file = serializers.FileField(help_text="Файл для импорта (CSV, JSON или XLSX).")
    model_name = serializers.ChoiceField(
        choices=list(VALID_MODELS),
        help_text="Модель для импорта: nodes или products.",
    )
    file_format = serializers.ChoiceField(
        choices=list(VALID_FORMATS),
        help_text="Формат файла: csv, json или xlsx.",
    )
    import_mode = serializers.ChoiceField(
        choices=list(VALID_MODES),
        default="upsert",
        help_text="Режим импорта: insert_only, upsert (по умолчанию) или replace.",
    )


class ExportJobSerializer(serializers.ModelSerializer):
    """Сериализатор для чтения статуса ExportJob."""

    class Meta:
        model = ExportJob
        fields = [
            "id",
            "model_name",
            "file_format",
            "node_id_filter",
            "status",
            "records_exported",
            "errors",
            "created_at",
            "completed_at",
        ]
        read_only_fields = fields


class ExportJobCreateSerializer(serializers.Serializer):
    """Сериализатор для запуска задания экспорта."""

    model_name = serializers.ChoiceField(
        choices=list(VALID_MODELS),
        help_text="Модель для экспорта: nodes или products.",
    )
    file_format = serializers.ChoiceField(
        choices=list(VALID_FORMATS),
        help_text="Формат файла: csv, json или xlsx.",
    )
    node_id_filter = serializers.IntegerField(
        required=False,
        allow_null=True,
        help_text="Фильтровать товары по ID узла сети (только для model_name=products).",
    )
