"""
Сборка текста системной инструкции для конкретного scope.

``get_system_instruction_text(scope)`` возвращает финальный текст
инструкции, готовый к подмешиванию в system-prompt:

1. Загружает активную ``SystemInstruction(scope=...)``.
2. Если есть прикреплённый файл — извлекает текст и конкатенирует
   с полем ``text`` (через разделитель).
3. Обрезает результат до ``RAG_INSTRUCTION_TEXT_LIMIT`` символов.
4. Возвращает ``None``, если запись отсутствует или она ``is_active=False``,
   а файл и текст пустые.

Кеширование на уровне процесса не применяется (KISS): лишний SELECT
на запрос пренебрежимо мал по сравнению с самим LLM-вызовом.
"""

from __future__ import annotations

from ai_assistant.models import SystemInstruction
from ai_assistant.rag.parser import UnsupportedFormatError, extract_text
from electronics_network.config import app_settings


def _read_file_text(field) -> str:
    """Безопасно вытащить текст из FileField; вернуть ''. при любой ошибке."""
    try:
        with field.open("rb") as f:
            data = f.read()
    except (FileNotFoundError, OSError, ValueError):
        return ""
    try:
        return extract_text(data)
    except UnsupportedFormatError:
        return ""


def get_system_instruction_text(scope: str) -> str | None:
    """Финальный текст активной инструкции данного scope или None."""
    try:
        instr = SystemInstruction.objects.get(scope=scope, is_active=True)
    except SystemInstruction.DoesNotExist:
        return None

    parts: list[str] = []
    if instr.text:
        parts.append(instr.text.strip())

    if instr.file:
        file_text = _read_file_text(instr.file).strip()
        if file_text:
            parts.append(file_text)

    if not parts:
        return None

    combined = "\n\n".join(parts)
    limit = app_settings.rag_instruction_text_limit
    if len(combined) > limit:
        combined = combined[:limit]
    return combined
