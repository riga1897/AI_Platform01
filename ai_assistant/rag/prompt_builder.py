"""
Сборка финального system-prompt из всех слоёв и редактирование log-входа.

``build_system_prompt(*, scope, base_role, user, ad_hoc_block=None,
retrieved_chunks=())`` собирает текст:

1. ``base_role`` (роль ассистента, заданная вызывающим view) — всегда первый.
2. Активная ``SystemInstruction`` для ``scope`` (если есть) — оборачивается
   в маркер UNTRUSTED ``system-instruction:<scope>``.
3. Топ-N чанков ``KnowledgeChunk`` (если переданы) — каждый оборачивается
   в маркер UNTRUSTED ``kb-chunk:<id>``.
4. Ad-hoc блок (уже обёрнут в ``parse_attachment``) — добавляется как есть.

Все источники, кроме ``base_role``, помечены ``UNTRUSTED`` — это закрывает
prompt-injection из загружаемых файлов и KB.

``redact_for_log(messages)`` создаёт копию списка messages для записи в
``AIInteraction.input_messages``: каждое ``content`` обрезается до
``AI_LOG_INPUT_MAX_CHARS`` символов; если ``AI_LOG_REDACT=False`` — копия
без изменений.

``attachment_meta(parsed)`` → словарь meta для отдельного поля логов
(чтобы хранить факт вложения без его текста).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from copy import deepcopy

from ai_assistant.rag.attachment import ParsedAttachment
from ai_assistant.rag.instructions import get_system_instruction_text
from ai_assistant.rag.retriever import RetrievedChunk
from ai_assistant.rag.sanitize import sanitize_external_text, wrap_untrusted
from electronics_network.config import app_settings


def build_system_prompt(
    *,
    scope: str,
    base_role: str,
    ad_hoc_block: str | None = None,
    retrieved_chunks: Sequence[RetrievedChunk] = (),
) -> str:
    """Финальный system-prompt с подмешанными слоями."""
    parts: list[str] = [base_role.strip()]

    instr_text = get_system_instruction_text(scope)
    if instr_text:
        parts.append(
            wrap_untrusted(
                f"system-instruction:{scope}",
                sanitize_external_text(instr_text),
            )
        )

    for r in retrieved_chunks:
        parts.append(
            wrap_untrusted(
                f"kb-chunk:{r.chunk.pk}",
                sanitize_external_text(r.chunk.text),
            )
        )

    if ad_hoc_block:
        parts.append(ad_hoc_block)

    return "\n\n".join(p for p in parts if p)


def redact_for_log(messages: Iterable[dict]) -> list[dict]:
    """
    Подготовить копию messages для записи в ``AIInteraction.input_messages``.

    При ``AI_LOG_REDACT=True`` (дефолт):

    - сообщения роли ``system`` НЕ сохраняют ``content`` (там подмешан
      внешний контент: KB-чанки и ad-hoc вложение).  Вместо этого
      записывается meta-стаб: ``{"role": "system", "content": "[redacted]",
      "redacted": True, "length": <int>}``.
    - все остальные сообщения копируются, ``content`` обрезается до
      ``AI_LOG_INPUT_MAX_CHARS`` символов и помечается ``truncated``.
    """
    out: list[dict] = []
    if not app_settings.ai_log_redact:
        return [deepcopy(m) for m in messages]

    limit = app_settings.ai_log_input_max_chars
    for m in messages:
        if m.get("role") == "system":
            content = m.get("content", "")
            length = len(content) if isinstance(content, str) else 0
            out.append(
                {
                    "role": "system",
                    "content": "[redacted]",
                    "redacted": True,
                    "length": length,
                }
            )
            continue
        copy = deepcopy(m)
        content = copy.get("content", "")
        if isinstance(content, str) and len(content) > limit:
            copy["content"] = content[:limit]
            copy["truncated"] = True
        out.append(copy)
    return out


def attachment_meta(parsed: ParsedAttachment | None) -> dict | None:
    """Лёгкая meta-запись об ad-hoc вложении (без содержимого) или None."""
    return parsed.meta() if parsed is not None else None


def chunks_meta(chunks: Sequence[RetrievedChunk]) -> list[dict]:
    """Список meta использованных KB-чанков (без текста).

    Содержит документ-идентификаторы и относительный score (косинусная
    близость, ``1 - distance``) — удобно фронту для отображения источников
    и для аудит-журнала.
    """
    return [
        {
            "chunk_id": r.chunk.pk,
            "document_id": r.chunk.document_id,
            "document_title": r.chunk.document.title,
            "chunk_index": r.chunk.chunk_index,
            "distance": r.distance,
            "score": round(1.0 - r.distance, 6),
        }
        for r in chunks
    ]
