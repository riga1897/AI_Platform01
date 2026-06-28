"""
Private file storage for sensitive uploads (e.g. SystemInstruction files).

Файлы, сохранённые через ``private_storage``, лежат в ``BASE_DIR/private_media/``
и **не** обслуживаются ни Django ``MEDIA_URL``, ни WhiteNoise.
Их содержимое доступно только через явные view-функции с проверкой прав
доступа (например, admin-guard ``electronics_network.docs_auth``).

Архитектурное решение: исключить риск, что секретный файл «вытечёт» в
публичный URL по угаданному пути ``/media/system_instructions/...``.
"""

from __future__ import annotations

from pathlib import Path

from django.core.files.storage import FileSystemStorage

BASE_DIR: Path = Path(__file__).resolve().parent.parent
PRIVATE_MEDIA_ROOT: Path = BASE_DIR / "private_media"


class PrivateFileSystemStorage(FileSystemStorage):
    """
    Хранит файлы в ``private_media/`` без публичного base_url.

    ``url()`` возвращает пустую строку — это явный сигнал, что прямой
    download через MEDIA_URL невозможен; файл должен отдаваться через
    защищённый view.
    """

    def __init__(self, location: str | None = None) -> None:
        super().__init__(
            location=str(location) if location else str(PRIVATE_MEDIA_ROOT),
            base_url=None,
        )

    def url(self, name: str) -> str:  # type: ignore[override]
        # Подавляем публичный URL — только защищённые view-функции
        # умеют отдавать содержимое (с проверкой прав).
        return ""


private_storage = PrivateFileSystemStorage()
