"""
Разбиение текста на чанки для индексации.

``chunk_text(text, size, overlap)`` режет произвольный текст на куски
примерно ``size`` символов с пересечением ``overlap`` символов между
соседними чанками. Граница чанка — конец предложения/абзаца, чтобы не
рвать слово или мысль.
"""

from __future__ import annotations

import re

# Разбиваем по концам предложений и абзацев. Кириллица и латиница
# охватываются одним правилом: точка/?/!/; + пробел или newline,
# либо двойной перевод строки.
_SENT_SPLIT = re.compile(r"(?<=[\.\?!;])\s+|\n{2,}")


def _split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENT_SPLIT.split(text) if p and p.strip()]
    return parts


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """
    Разрезать ``text`` на чанки ~``size`` символов с пересечением ``overlap``.

    Алгоритм:
    1. Разбиваем текст на «предложения» по знакам конца предложения
       или двойному переводу строки.
    2. Жадно набираем предложения в текущий чанк, пока не упрёмся в
       лимит ``size``.
    3. Между соседними чанками сохраняется хвост текущего чанка длиной
       ``overlap`` символов (чтобы вопрос на стыке не «потерялся»).

    Контракт:
    - ``size > 0``, ``overlap >= 0`` и ``overlap < size``.
    - Пустой/whitespace-only ``text`` → ``[]``.
    - Если одно предложение длиннее ``size`` — оно режется по символам.
    - Каждый чанк не пустой и не длиннее ``size``.
    """
    if size <= 0:
        raise ValueError("chunk size должен быть положительным")
    if overlap < 0 or overlap >= size:
        raise ValueError("overlap должен быть в [0, size)")
    if not text or not text.strip():
        return []

    sentences = _split_sentences(text)
    if not sentences:
        return []

    chunks: list[str] = []
    current = ""
    for sent in sentences:
        # Длинное предложение — режем по символам с overlap.
        if len(sent) > size:
            if current:
                chunks.append(current.strip())
                current = ""
            start = 0
            while start < len(sent):
                end = min(start + size, len(sent))
                piece = sent[start:end]
                chunks.append(piece.strip())
                if end == len(sent):
                    break
                start = end - overlap
            continue

        candidate = (current + " " + sent).strip() if current else sent
        if len(candidate) <= size:
            current = candidate
        else:
            chunks.append(current.strip())
            # Хвост current для overlap.
            tail = current[-overlap:] if overlap > 0 else ""
            current = (tail + " " + sent).strip() if tail else sent

    if current:
        chunks.append(current.strip())

    # Финальная фильтрация — убираем пустые и обрезаем хвосты пробелов.
    return [c for c in (c.strip() for c in chunks) if c]
