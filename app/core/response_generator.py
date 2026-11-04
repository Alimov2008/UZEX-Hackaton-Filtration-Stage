"""Response generator — produces the final natural language answer.

Formats verified database results into human-readable responses in
Uzbek or Russian, using LLM for natural phrasing or templates as fallback.
"""

import json
from typing import Any, Dict, Optional
from app.api.schemas import AskResponse, AnswerStatus, EvidenceMetadata, QueryResult
from app.llm.client import generate_answer


def format_number(val: Any, is_currency: bool = False) -> str:
    """Format numbers for display."""
    if val is None:
        return "N/A"
    try:
        v = float(val)
        if is_currency:
            if v >= 1e12:
                return f"{v/1e12:.2f} trillion UZS"
            if v >= 1e9:
                return f"{v/1e9:.2f} billion UZS"
            if v >= 1e6:
                return f"{v/1e6:.2f} million UZS"
        if isinstance(val, int) or (isinstance(val, float) and val == int(v)):
            return f"{int(v):,}"
        return f"{v:,.2f}"
    except (TypeError, ValueError):
        return str(val)


def format_number_uzs(val: Any, language: str) -> str:
    """Format UZS amounts with language-appropriate units."""
    if val is None:
        return "N/A"
    try:
        v = float(val)
        if language == "ru":
            if v >= 1e12:
                return f"{v/1e12:.2f} трлн сум"
            if v >= 1e9:
                return f"{v/1e9:.2f} млрд сум"
            if v >= 1e6:
                return f"{v/1e6:.2f} млн сум"
            return f"{v:,.0f} сум"
        elif language == "uz":
            if v >= 1e12:
                return f"{v/1e12:.2f} trillion so'm"
            if v >= 1e9:
                return f"{v/1e9:.2f} milliard so'm"
            if v >= 1e6:
                return f"{v/1e6:.2f} million so'm"
            return f"{v:,.0f} so'm"
        else:
            return format_number(val, is_currency=True)
    except (TypeError, ValueError):
        return str(val)


def build_result_summary(columns: list, rows: list, language: str) -> dict:
    """Builds a compact result dict for passing to the LLM."""
    result = {"columns": columns, "rows": []}
    for row in rows[:10]:
        row_dict = {}
        for col, val in zip(columns, row):
            # Format amounts
            if "uzs" in col.lower() or "amount" in col.lower():
                row_dict[col] = format_number_uzs(val, language)
                row_dict[f"{col}_raw"] = float(val) if val is not None else None
            elif isinstance(val, float):
                row_dict[col] = format_number(val)
            else:
                row_dict[col] = val
        result["rows"].append(row_dict)
    result["total_records"] = len(rows)
    return result


class ResponseGenerator:
    """Generates final answers from verified query results."""

    @staticmethod
    def generate(
        question: str,
        language: str,
        status: AnswerStatus,
        result: Optional[QueryResult],
        evidence: Optional[EvidenceMetadata],
        entity_resolution: Optional[Dict[str, Any]] = None,
        refusal_reason: Optional[str] = None,
    ) -> AskResponse:
        """Creates the complete AskResponse object."""

        if status == AnswerStatus.SUCCESS and result:
            result_summary = build_result_summary(result.columns, result.rows, language)
            answer_text = generate_answer(language, result_summary, question)
            verified = True
        elif status == AnswerStatus.NO_DATA:
            answer_text = ResponseGenerator._no_data_message(language, refusal_reason)
            verified = False
        elif status == AnswerStatus.AMBIGUOUS:
            answer_text = ResponseGenerator._ambiguous_message(language, entity_resolution)
            verified = False
        elif status == AnswerStatus.UNSUPPORTED:
            answer_text = ResponseGenerator._unsupported_message(language)
            verified = False
        else:
            answer_text = ResponseGenerator._error_message(language)
            verified = False

        return AskResponse(
            status=status,
            language=language,
            answer=answer_text,
            verified=verified,
            evidence=evidence,
            query_result=result,
        )

    @staticmethod
    def _no_data_message(language: str, reason: Optional[str] = None) -> str:
        if language == "ru":
            msg = "По данному запросу данные в реестре биржевых сделок не найдены."
            if reason:
                msg += f" Причина: {reason}"
            return msg
        elif language == "uz":
            msg = "Ushbu so'rov bo'yicha birja bitimlar reyestrida ma'lumot topilmadi."
            if reason:
                msg += f" Sabab: {reason}"
            return msg
        return f"No data found for this query. {reason or ''}"

    @staticmethod
    def _ambiguous_message(language: str, entity_resolution: Optional[Dict] = None) -> str:
        candidates = []
        if entity_resolution and "candidates" in entity_resolution:
            candidates = [c.get("display", "") for c in entity_resolution["candidates"][:3]]

        if language == "ru":
            msg = "Запрос неоднозначен — найдено несколько похожих объектов."
            if candidates:
                msg += f" Уточните, какой именно: {', '.join(candidates)}"
            return msg
        elif language == "uz":
            msg = "So'rov noaniq — bir nechta o'xshash ob'ektlar topildi."
            if candidates:
                msg += f" Qaysi biri ekanini aniqlashtiring: {', '.join(candidates)}"
            return msg
        return f"Ambiguous query. Multiple matches found: {', '.join(candidates)}"

    @staticmethod
    def _unsupported_message(language: str) -> str:
        if language == "ru":
            return "Данный тип запроса не поддерживается системой аналитики биржи."
        elif language == "uz":
            return "Ushbu so'rov turi birja analitika tizimi tomonidan qo'llab-quvvatlanmaydi."
        return "This query type is not supported by the exchange analytics system."

    @staticmethod
    def _error_message(language: str) -> str:
        if language == "ru":
            return "Произошла ошибка при выполнении запроса. Попробуйте переформулировать вопрос."
        elif language == "uz":
            return "So'rovni bajarishda xatolik yuz berdi. Savolni qayta shakllantiring."
        return "An error occurred while processing your query. Please try rephrasing."
