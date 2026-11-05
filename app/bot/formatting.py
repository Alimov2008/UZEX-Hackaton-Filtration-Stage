"""Pure formatting helpers: AskResponse -> Telegram HTML message(s).

No aiogram imports here, so this module is unit-testable without a bot token.
HTML parse mode is used instead of MarkdownV2 because it only needs
escaping of <, > and & (MarkdownV2 requires escaping ~18 characters and a
single miss makes Telegram reject the whole message).
"""

from __future__ import annotations

import html
from typing import Any, List

from app.api.schemas import AnswerStatus, AskResponse

TELEGRAM_LIMIT = 4096
SAFE_LIMIT = 3900  # leave headroom for tags
MAX_TABLE_ROWS = 10
MAX_CELL_WIDTH = 28

LABELS = {
    "ru": {
        "verified": "✅ Проверено по данным реестра",
        "not_verified": "⚠️ Ответ не подтверждён данными",
        "evidence": "Основание",
        "period": "Период",
        "aggregation": "Расчёт",
        "grouping": "Группировка",
        "records": "Строк в результате",
        "time": "Время запроса",
        "source": "Источник",
        "more": "… показаны первые {n} из {total} строк",
    },
    "uz": {
        "verified": "✅ Reyestr maʼlumotlari bilan tasdiqlangan",
        "not_verified": "⚠️ Javob maʼlumotlar bilan tasdiqlanmagan",
        "evidence": "Asos",
        "period": "Davr",
        "aggregation": "Hisoblash",
        "grouping": "Guruhlash",
        "records": "Natijadagi qatorlar",
        "time": "So‘rov vaqti",
        "source": "Manba",
        "more": "… {total} qatordan dastlabki {n} tasi ko‘rsatildi",
    },
    "en": {
        "verified": "✅ Verified against the exchange registry",
        "not_verified": "⚠️ Answer not backed by data",
        "evidence": "Evidence",
        "period": "Period",
        "aggregation": "Calculation",
        "grouping": "Grouping",
        "records": "Result rows",
        "time": "Query time",
        "source": "Source",
        "more": "… showing first {n} of {total} rows",
    },
}


def _labels(language: str) -> dict:
    return LABELS.get(language, LABELS["ru"])


def _fmt_cell(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return f"{value:,}".replace(",", " ")
    if isinstance(value, float):
        if value == int(value) and abs(value) < 1e15:
            return f"{int(value):,}".replace(",", " ")
        return f"{value:,.2f}".replace(",", " ")
    text = str(value)
    if len(text) > MAX_CELL_WIDTH:
        text = text[: MAX_CELL_WIDTH - 1] + "…"
    return text


def format_table(columns: List[str], rows: List[List[Any]], language: str = "ru") -> str:
    """Monospace table (as <pre>) of the first rows. Returns '' if not useful.

    A single-cell result is already stated in the answer text, so no table.
    """
    if not rows or not columns or (len(rows) == 1 and len(columns) == 1):
        return ""
    shown = rows[:MAX_TABLE_ROWS]
    cells = [[_fmt_cell(v) for v in r] for r in shown]
    widths = [
        max(len(str(c)), *(len(r[i]) for r in cells)) for i, c in enumerate(columns)
    ]
    widths = [min(w, MAX_CELL_WIDTH) for w in widths]

    def line(vals: List[str]) -> str:
        return " | ".join(v.ljust(widths[i])[: widths[i]] for i, v in enumerate(vals))

    out = [line([str(c) for c in columns]), "-+-".join("-" * w for w in widths)]
    out += [line(r) for r in cells]
    if len(rows) > len(shown):
        out.append(_labels(language)["more"].format(n=len(shown), total=len(rows)))
    return "<pre>" + html.escape("\n".join(out), quote=False) + "</pre>"


def format_evidence(resp: AskResponse) -> str:
    ev = resp.evidence
    if not ev or resp.status != AnswerStatus.SUCCESS:
        return ""
    L = _labels(resp.language)
    parts = [f"<b>{L['evidence']}</b>", f"{L['source']}: <code>{html.escape(ev.source_table, quote=False)}</code>"]
    if ev.period:
        parts.append(f"{L['period']}: {html.escape(str(ev.period), quote=False)}")
    if ev.aggregation_type:
        parts.append(f"{L['aggregation']}: <code>{html.escape(ev.aggregation_type, quote=False)}</code>")
    if ev.grouping_dimension:
        parts.append(f"{L['grouping']}: <code>{html.escape(ev.grouping_dimension, quote=False)}</code>")
    parts.append(f"{L['records']}: {ev.matching_records}")
    parts.append(f"{L['time']}: {ev.query_execution_time_ms:.0f} ms")
    return "\n".join(parts)


def _split(text: str, limit: int = SAFE_LIMIT) -> List[str]:
    """Split on blank lines / newlines without cutting inside a <pre> block."""
    if len(text) <= limit:
        return [text]
    chunks, cur = [], ""
    for block in text.split("\n\n"):
        candidate = (cur + "\n\n" + block) if cur else block
        if len(candidate) <= limit:
            cur = candidate
            continue
        if cur:
            chunks.append(cur)
        cur = block[:limit]  # a single block never exceeds limit by construction
    if cur:
        chunks.append(cur)
    return chunks


def format_response(resp: AskResponse) -> List[str]:
    """Return one or more HTML messages for the response."""
    L = _labels(resp.language)
    head = html.escape(resp.answer, quote=False)
    flag = L["verified"] if resp.verified else L["not_verified"]
    sections = [f"{head}\n\n<i>{flag}</i>"]

    if resp.status == AnswerStatus.SUCCESS and resp.query_result:
        table = format_table(resp.query_result.columns, resp.query_result.rows, resp.language)
        if table:
            sections.append(table)
    evidence = format_evidence(resp)
    if evidence:
        sections.append(evidence)
    return _split("\n\n".join(sections))
