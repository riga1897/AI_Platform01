"""
Модели для отслеживания заданий импорта/экспорта данных.

ImportJob — журнал каждой операции импорта (файл, формат, режим, результат).
ExportJob — журнал каждой операции экспорта (модель, формат, путь, результат).
"""

from __future__ import annotations

from django.db import models


class ImportJob(models.Model):
    """Журнал задания на импорт данных из файла."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Ожидание"
        RUNNING = "RUNNING", "Выполняется"
        DONE = "DONE", "Завершено"
        FAILED = "FAILED", "Ошибка"

    file_name = models.CharField(max_length=255, verbose_name="Имя файла")
    model_name = models.CharField(
        max_length=50,
        verbose_name="Модель",
        help_text="nodes или products",
    )
    file_format = models.CharField(max_length=10, verbose_name="Формат файла")
    import_mode = models.CharField(max_length=20, verbose_name="Режим импорта")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Статус",
    )
    records_created = models.IntegerField(default=0, verbose_name="Создано записей")
    records_updated = models.IntegerField(default=0, verbose_name="Обновлено записей")
    records_failed = models.IntegerField(default=0, verbose_name="Ошибок")
    errors = models.TextField(blank=True, default="", verbose_name="Ошибки")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Завершено")

    class Meta:
        verbose_name = "Задание на импорт"
        verbose_name_plural = "Задания на импорт"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"ImportJob #{self.pk}: {self.model_name} / {self.file_format} / {self.status}"


class ExportJob(models.Model):
    """Журнал задания на экспорт данных в файл."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Ожидание"
        RUNNING = "RUNNING", "Выполняется"
        DONE = "DONE", "Завершено"
        FAILED = "FAILED", "Ошибка"

    model_name = models.CharField(
        max_length=50,
        verbose_name="Модель",
        help_text="nodes или products",
    )
    file_format = models.CharField(max_length=10, verbose_name="Формат файла")
    output_path = models.CharField(max_length=500, verbose_name="Путь к файлу")
    node_id_filter = models.IntegerField(null=True, blank=True, verbose_name="Фильтр по ID узла")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Статус",
    )
    records_exported = models.IntegerField(default=0, verbose_name="Экспортировано записей")
    errors = models.TextField(blank=True, default="", verbose_name="Ошибки")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Завершено")

    class Meta:
        verbose_name = "Задание на экспорт"
        verbose_name_plural = "Задания на экспорт"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"ExportJob #{self.pk}: {self.model_name} / {self.file_format} / {self.status}"
