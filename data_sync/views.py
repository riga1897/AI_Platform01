"""
DRF-представления для REST API синхронизации данных.

POST /api/v1/data-sync/import/             — загрузить файл, запустить ImportJob
GET  /api/v1/data-sync/import/{id}/        — статус ImportJob
POST /api/v1/data-sync/export/             — запустить ExportJob
GET  /api/v1/data-sync/export/{id}/download/ — скачать готовый файл экспорта

Права доступа: IsActiveEmployee (только сотрудники и администраторы).
"""

from __future__ import annotations

import uuid
import tempfile
from pathlib import Path

from django.http import FileResponse
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.mixins import RetrieveModelMixin
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from data_sync.models import ExportJob, ImportJob
from data_sync.serializers import (
    ExportJobCreateSerializer,
    ExportJobSerializer,
    ImportJobCreateSerializer,
    ImportJobSerializer,
)
from network.permissions import IsActiveEmployee

_IMPORTS_DIR = Path(tempfile.gettempdir()) / "ai_e_retail" / "imports"
_EXPORTS_DIR = Path("media/exports")


class ImportJobViewSet(RetrieveModelMixin, GenericViewSet):
    """
    ViewSet для управления заданиями импорта.

    create   — POST /api/v1/data-sync/import/        Загрузить файл и запустить импорт.
    retrieve — GET  /api/v1/data-sync/import/{id}/   Получить статус задания.
    """

    permission_classes = [IsActiveEmployee]
    queryset = ImportJob.objects.all()

    def get_serializer_class(self):
        if self.action == "create":
            return ImportJobCreateSerializer
        return ImportJobSerializer

    @extend_schema(
        request=ImportJobCreateSerializer,
        responses={
            201: ImportJobSerializer,
            400: OpenApiResponse(description="Ошибка валидации"),
            403: OpenApiResponse(description="Нет прав доступа"),
        },
        summary="Запустить импорт данных",
        description=(
            "Принимает multipart/form-data: файл (CSV/JSON/XLSX), model_name, "
            "file_format и import_mode. Создаёт ImportJob и ставит задачу в очередь. "
            "Возвращает ImportJob ID для последующего опроса статуса."
        ),
    )
    def create(self, request: Request) -> Response:
        serializer = ImportJobCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        uploaded_file = serializer.validated_data["file"]
        model_name: str = serializer.validated_data["model_name"]
        file_format: str = serializer.validated_data["file_format"]
        import_mode: str = serializer.validated_data["import_mode"]

        _IMPORTS_DIR.mkdir(parents=True, exist_ok=True)
        safe_name = f"{uuid.uuid4()}_{Path(uploaded_file.name).name}"
        file_path = _IMPORTS_DIR / safe_name
        with open(file_path, "wb") as fh:
            for chunk in uploaded_file.chunks():
                fh.write(chunk)

        job = ImportJob.objects.create(
            file_name=uploaded_file.name,
            model_name=model_name,
            file_format=file_format,
            import_mode=import_mode,
            status=ImportJob.Status.PENDING,
        )

        from data_sync.tasks import run_import_job

        run_import_job.delay(job.pk, str(file_path.resolve()))

        out = ImportJobSerializer(job)
        return Response(out.data, status=status.HTTP_201_CREATED)


class ExportJobViewSet(RetrieveModelMixin, GenericViewSet):
    """
    ViewSet для управления заданиями экспорта.

    create   — POST /api/v1/data-sync/export/              Запустить экспорт.
    retrieve — GET  /api/v1/data-sync/export/{id}/         Получить статус задания.
    download — GET  /api/v1/data-sync/export/{id}/download/ Скачать файл.
    """

    permission_classes = [IsActiveEmployee]
    queryset = ExportJob.objects.all()

    def get_serializer_class(self):
        if self.action == "create":
            return ExportJobCreateSerializer
        return ExportJobSerializer

    @extend_schema(
        request=ExportJobCreateSerializer,
        responses={
            201: ExportJobSerializer,
            400: OpenApiResponse(description="Ошибка валидации"),
            403: OpenApiResponse(description="Нет прав доступа"),
        },
        summary="Запустить экспорт данных",
        description=(
            "Принимает JSON: model_name, file_format и опциональный node_id_filter. "
            "Создаёт ExportJob и ставит задачу в очередь. "
            "Возвращает ExportJob ID для последующего скачивания файла."
        ),
    )
    def create(self, request: Request) -> Response:
        serializer = ExportJobCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        model_name: str = serializer.validated_data["model_name"]
        file_format: str = serializer.validated_data["file_format"]
        node_id_filter: int | None = serializer.validated_data.get("node_id_filter")

        _EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
        output_path = _EXPORTS_DIR / f"{uuid.uuid4()}_{model_name}.{file_format}"

        job = ExportJob.objects.create(
            model_name=model_name,
            file_format=file_format,
            output_path=str(output_path),
            node_id_filter=node_id_filter,
            status=ExportJob.Status.PENDING,
        )

        from data_sync.tasks import run_export_job

        run_export_job.delay(job.pk)

        out = ExportJobSerializer(job)
        return Response(out.data, status=status.HTTP_201_CREATED)

    @extend_schema(
        responses={
            200: OpenApiResponse(description="Файл готов — возвращается FileResponse"),
            404: OpenApiResponse(description="Задание не найдено или файл отсутствует на диске"),
            409: OpenApiResponse(description="Задание ещё не завершено"),
        },
        summary="Скачать результат экспорта",
        description=(
            "Возвращает файл экспорта, если ExportJob имеет статус DONE. "
            "Если задание ещё выполняется — 409 Conflict. "
            "Если файл не найден на диске — 404 Not Found."
        ),
    )
    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request: Request, pk: int | None = None) -> Response | FileResponse:
        job: ExportJob = self.get_object()

        if job.status != ExportJob.Status.DONE:
            return Response(
                {"detail": f"Файл ещё не готов. Статус задания: {job.status}"},
                status=status.HTTP_409_CONFLICT,
            )

        file_path = Path(job.output_path)
        if not file_path.exists():
            return Response(
                {"detail": "Файл не найден на диске. Возможно, он был удалён."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return FileResponse(
            open(file_path, "rb"),  # noqa: SIM115
            as_attachment=True,
            filename=file_path.name,
        )
