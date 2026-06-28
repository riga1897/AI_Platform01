"""
Универсальный парсер документов TXT/PDF.

Используется тремя слоями:
- индексация KnowledgeDocument,
- предобработка SystemInstruction-файла,
- ad-hoc вложение пользователя.

Безопасность:
- Формат определяется по сигнатуре файла (magic bytes), а не по
  расширению или Content-Type.  Это закрывает риск загрузки бинарника
  под видом TXT/PDF.
"""

from __future__ import annotations

import io


class UnsupportedFormatError(ValueError):
    """Поднимается, если содержимое не похоже ни на TXT, ни на PDF."""


_PDF_MAGIC = b"%PDF-"
_PROBE_BYTES = 8 * 1024  # сколько байт читаем для определения формата


def sniff_format(data: bytes) -> str:
    """
    Определить формат потока: ``"PDF"`` или ``"TXT"``.

    PDF — по магической сигнатуре ``%PDF-`` в первых байтах.
    TXT — если данные:
      - не содержат NUL-байтов в первых 4 КБ,
      - доля «непечатных» control-байтов (<0x20, кроме TAB/LF/CR) ниже 5 %
        (защита от бинарника в CP1251-окне, который декодируется без ошибок),
      - и при этом успешно декодируются хотя бы одним из (UTF-8, CP1251).

    Иначе — :class:`UnsupportedFormatError`.
    """
    head = data[:_PROBE_BYTES]
    if head.startswith(_PDF_MAGIC):
        return "PDF"

    # NUL-байты в первой 4КБ — почти наверняка бинарный файл.
    if b"\x00" in head[:4096]:
        raise UnsupportedFormatError(
            "Бинарный файл (содержит NUL-байты). Поддерживаются только TXT и PDF."
        )

    # Эвристика «бинарь vs текст»: считаем control-байты (<0x20),
    # исключая TAB(0x09), LF(0x0A), CR(0x0D).  >5 % control-байтов →
    # бинарь.  Это закрывает бypass через CP1251 (которое декодирует
    # любую байтовую последовательность без NUL).
    if head:
        allowed_low = {0x09, 0x0A, 0x0D}
        ctrl = sum(1 for b in head if b < 0x20 and b not in allowed_low)
        if ctrl / len(head) > 0.05:
            raise UnsupportedFormatError(
                "Похоже на бинарный файл (слишком много control-байтов)."
            )

    for encoding in ("utf-8", "cp1251"):
        try:
            head.decode(encoding)
            return "TXT"
        except UnicodeDecodeError:
            continue

    raise UnsupportedFormatError(
        "Не удалось определить формат файла: ни PDF, ни валидный TXT."
    )


def _decode_txt(data: bytes) -> str:
    """Декодировать байты как текст: сначала UTF-8, иначе CP1251.

    Raises:
        UnsupportedFormatError: если ни UTF-8, ни CP1251 не могут декодировать данные.
    """
    for encoding in ("utf-8", "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnsupportedFormatError(
        "Не удалось декодировать файл: поддерживаются UTF-8 и CP1251."
    )


def _extract_pdf(data: bytes) -> str:
    """Вытащить текстовый слой PDF через pypdf."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages: list[str] = []
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001 — pypdf может бросать разное
            text = ""
        if text:
            pages.append(text)
    return "\n\n".join(pages)


def extract_text(data: bytes, *, declared_format: str | None = None) -> str:
    """
    Вернуть текстовое содержимое из ``data`` (TXT или PDF).

    Если ``declared_format`` передан, он сверяется с результатом
    ``sniff_format`` — несоответствие → :class:`UnsupportedFormatError`.
    """
    actual = sniff_format(data)
    if declared_format and declared_format.upper() != actual:
        raise UnsupportedFormatError(
            f"Заявленный формат '{declared_format}' не совпадает с фактическим '{actual}'."
        )

    if actual == "PDF":
        return _extract_pdf(data)
    return _decode_txt(data)
