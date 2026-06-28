"""
Обработка ad-hoc вложения пользователя к одному AI-запросу.

Контракт:
- Файл TXT или PDF, размер ≤ ``RAG_ADHOC_MAX_BYTES`` (5 МБ дефолт).
- Парсится в RAM, обрезается до ``RAG_ADHOC_TEXT_LIMIT`` символов
  (12 000 дефолт), оборачивается в маркер UNTRUSTED.
- НЕ сохраняется ни в БД, ни на диск.
- В ``AIInteraction.input_messages`` фиксируется только meta
  (имя файла + размер), а не содержимое — см. ``attachment_meta``.
"""

from __future__ import annotations

from dataclasses import dataclass

from ai_assistant.rag.parser import UnsupportedFormatError, extract_text
from ai_assistant.rag.sanitize import sanitize_external_text, wrap_untrusted
from electronics_network.config import app_settings


class AttachmentTooLargeError(ValueError):
    """Размер ad-hoc вложения превышает ``RAG_ADHOC_MAX_BYTES``."""


@dataclass(frozen=True)
class ParsedAttachment:
    """Готовый блок текста + meta, извлечённые из ad-hoc вложения."""

    name: str
    size: int
    text_block: str  # Уже sanitized + wrapped UNTRUSTED, готов в system-prompt.
    truncated: bool

    def meta(self) -> dict[str, object]:
        """Лёгкая meta-запись для логов AIInteraction (без содержимого)."""
        return {
            "name": self.name,
            "bytes": self.size,
            "truncated": self.truncated,
        }


def parse_attachment(uploaded_file) -> ParsedAttachment:
    """
    Считать UploadedFile, проверить размер, извлечь текст,
    обрезать и обернуть в UNTRUSTED-маркер.

    Бросает:
    - :class:`AttachmentTooLargeError` если размер превышает лимит;
    - :class:`UnsupportedFormatError` если содержимое — не TXT/PDF.
    """
    name = getattr(uploaded_file, "name", "attachment")
    size = getattr(uploaded_file, "size", None)

    max_bytes = app_settings.rag_adhoc_max_bytes
    if size is not None and size > max_bytes:
        raise AttachmentTooLargeError(
            f"Файл {name} превышает лимит {max_bytes} байт."
        )

    data = uploaded_file.read()
    if len(data) > max_bytes:
        raise AttachmentTooLargeError(
            f"Файл {name} превышает лимит {max_bytes} байт."
        )

    raw_text = extract_text(data)
    cleaned = sanitize_external_text(raw_text)
    limit = app_settings.rag_adhoc_text_limit
    truncated = len(cleaned) > limit
    if truncated:
        cleaned = cleaned[:limit]

    block = wrap_untrusted(f"attachment:{name}", cleaned)
    return ParsedAttachment(
        name=name,
        size=len(data),
        text_block=block,
        truncated=truncated,
    )
