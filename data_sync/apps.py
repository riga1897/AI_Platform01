"""
Конфигурация приложения data_sync.
"""

from django.apps import AppConfig


class DataSyncConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "data_sync"
    verbose_name = "Синхронизация данных"
