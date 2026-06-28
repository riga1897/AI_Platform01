"""
URL-маршруты приложения data_sync.

Все эндпоинты доступны через /api/v1/ (настроено в корневом urls.py).

POST   /api/v1/data-sync/import/              — запустить импорт (загрузить файл)
GET    /api/v1/data-sync/import/{id}/         — статус ImportJob
POST   /api/v1/data-sync/export/              — запустить экспорт
GET    /api/v1/data-sync/export/{id}/         — статус ExportJob
GET    /api/v1/data-sync/export/{id}/download/ — скачать готовый файл
"""

from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from data_sync.views import ExportJobViewSet, ImportJobViewSet

router = DefaultRouter()
router.register(r"data-sync/import", ImportJobViewSet, basename="import-job")
router.register(r"data-sync/export", ExportJobViewSet, basename="export-job")

urlpatterns: list = [
    path("", include(router.urls)),
]
