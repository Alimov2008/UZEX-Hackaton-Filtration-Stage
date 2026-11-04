"""LLM client wrapping Gemini API for structured question analysis.

Gracefully degrades if no API key is set — returns a structured fallback
so the rest of the pipeline can decide the best course of action.
"""

import json
import os
from typing import Any, Dict, Optional


def call_gemini(prompt: str, model: str = "gemini-2.0-flash") -> str:
    """Calls Gemini API with the given prompt. Returns raw text response.

    Falls back to empty JSON if no API key is configured.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        return ""

    try:
        import google.genai as genai
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "temperature": 0.0,
            }
        )
        return response.text or ""
    except Exception as e:
        return ""


def parse_json_response(text: str, default: Dict[str, Any]) -> Dict[str, Any]:
    """Safely parses a JSON string, returning default on failure."""
    if not text:
        return default
    # Strip markdown code fences if present
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return default


SYSTEM_PROMPT_ANALYZE = """You are a data analyst for UZEX (Uzbekistan Commodity Exchange) intelligence system.
Your role: analyze the user's question and extract structured information to build a database query.

Available tables and key fields:
- deals: deal_id, deal_date, deal_year, deal_month, product_name, unit, quantity_lots, lot_size, volume_units, 
         deal_amount, currency, amount_uzs, unit_price, trading_type, contract_type, contract_form, deal_status,
         seller_inn, buyer_inn, seller_broker, buyer_broker, region
- v_deals_enriched (deals joined with participants and brokers):
         seller_name, buyer_name, seller_broker_name, buyer_broker_name, product_category, product_group
- participants: inn, name, region, role
- contracts: contract_id, product_name, currency, lot_size, unit, category, industry
- brokers: broker_code, broker_name

Supported aggregations: COUNT, SUM, AVG, MIN, MAX, COUNT_DISTINCT

RULES:
1. Return ONLY valid JSON.
2. Never invent entity names, years, or numbers.
3. If the question is unclear or cannot be answered from the database, set intent="unsupported".
4. For currency aggregations on amount, always use "amount_uzs" (standardized UZS) for multi-currency comparison.
5. For volume (physical units), use "volume_units".

Return JSON with this exact structure:
{
  "language": "uz" | "ru" | "en",
  "intent": string (e.g. "count_trades", "top_product_by_volume", "top_participant_by_deals", etc.),
  "table_or_view": "deals" | "v_active_deals" | "v_deals_enriched" | "contracts" | "participants" | "brokers",
  "metrics": [{"aggregation": "COUNT"|"SUM"|"AVG"|"MIN"|"MAX"|"COUNT_DISTINCT", "column": "...", "alias": "..."}],
  "dimensions": ["column1", "column2"],
  "filters": [{"column": "...", "operator": "="|"!="|">"|">="|"<"|"<="|"IN"|"ILIKE"|"BETWEEN", "value": ..., "second_value": null}],
  "order_by": [{"column": "...", "direction": "ASC"|"DESC"}],
  "limit": null | integer,
  "distinct": false,
  "select_columns": [],
  "entity_mentions": {
    "participant_name": null | string,
    "product_name": null | string,
    "broker_name": null | string,
    "contract_id": null | string,
    "deal_id": null | string
  },
  "explanation": "Brief English description of what this query computes"
}
"""


def analyze_question(question: str) -> Dict[str, Any]:
    """Uses Gemini LLM to interpret the user's question into a structured query plan dict.

    Returns a default 'unsupported' plan if LLM is unavailable.
    """
    default = {
        "language": "ru",
        "intent": "unsupported",
        "table_or_view": "deals",
        "metrics": [],
        "dimensions": [],
        "filters": [],
        "order_by": [],
        "limit": None,
        "distinct": False,
        "select_columns": [],
        "entity_mentions": {
            "participant_name": None,
            "product_name": None,
            "broker_name": None,
            "contract_id": None,
            "deal_id": None,
        },
        "explanation": "Could not analyze question (LLM unavailable or unsupported)"
    }

    prompt = f"{SYSTEM_PROMPT_ANALYZE}\n\nQuestion: {question}"
    raw_response = call_gemini(prompt)
    result = parse_json_response(raw_response, default)
    return result


def generate_answer(language: str, result_data: Dict[str, Any], question: str) -> str:
    """Uses Gemini LLM to produce a natural language answer in the user's language.

    If LLM unavailable, falls back to a template-based answer.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "")

    # Template fallback always available
    value = result_data.get("value")
    entity = result_data.get("entity", "")
    metric_label = result_data.get("metric_label", "")

    if not api_key:
        return _template_answer(language, result_data, question)

    prompt = f"""You are a bilingual data analyst assistant for UZEX (Uzbekistan Commodity Exchange).
Your task: write a clear, concise answer to the user's question using ONLY the verified data provided.

Language: {'Uzbek (Latin)' if language == 'uz' else 'Russian (Cyrillic)' if language == 'ru' else 'English'}
Question: {question}
Verified result data: {json.dumps(result_data, ensure_ascii=False, default=str)}

Rules:
- Answer ONLY in the specified language.
- Use EXACTLY the numbers and names from "result_data". Do NOT round differently or invent values.
- Keep the answer to 1-3 sentences maximum.
- Do not start with "Sure," or "Of course," — go straight to the answer.
- If result is empty or no data, say so clearly.
"""
    try:
        import google.genai as genai
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=prompt,
            config={"temperature": 0.1}
        )
        return response.text.strip()
    except Exception:
        return _template_answer(language, result_data, question)


def _template_answer(language: str, result_data: Dict[str, Any], question: str) -> str:
    """Smart template-based answer fallback that produces readable sentences."""
    rows = result_data.get("rows", [])
    columns = result_data.get("columns", [])

    if not rows:
        if language == "ru":
            return "По данному запросу данные не найдены."
        elif language == "uz":
            return "Ushbu so'rov bo'yicha ma'lumot topilmadi."
        else:
            return "No data found for this query."

    # Single-cell COUNT result
    if len(columns) == 1 and len(rows) == 1:
        col = columns[0]
        val = rows[0]["columns"][0] if isinstance(rows[0], dict) else (
            list(rows[0].values())[0] if isinstance(rows[0], dict) else rows[0][0]
            if hasattr(rows[0], '__getitem__') else rows[0]
        )
        # Try to get from dict row structure
        if isinstance(rows[0], dict):
            val = list(rows[0].values())[0]

        def fmt_val(v):
            if v is None:
                return "noma'lum / неизвестно"
            try:
                f = float(str(v).replace(" ", "").replace(",", "."))
                if f >= 1e12:
                    return f"{f/1e12:.2f} trillion" if language not in ("ru", "uz") else \
                           f"{f/1e12:.2f} трлн сум" if language == "ru" else f"{f/1e12:.2f} trillion so'm"
                if f >= 1e9:
                    return f"{f/1e9:.2f} млрд сум" if language == "ru" else \
                           f"{f/1e9:.2f} milliard so'm" if language == "uz" else f"{f/1e9:.2f} B"
                if f == int(f):
                    return f"{int(f):,}"
                return f"{f:,.2f}"
            except Exception:
                return str(v)

        formatted = fmt_val(val)
        if language == "ru":
            return f"Результат: {formatted}."
        elif language == "uz":
            return f"Natija: {formatted}."
        return f"Result: {formatted}."

    # Multi-row result — format as compact table summary
    lines = []
    for i, row in enumerate(rows[:5]):
        if isinstance(row, dict):
            parts = [f"{k}: {v}" for k, v in row.items() if not k.endswith("_raw")]
        else:
            parts = [f"{col}: {val}" for col, val in zip(columns, row)]
        lines.append(f"{i+1}. " + " | ".join(str(p) for p in parts))

    summary = "\n".join(lines)
    total = result_data.get("total_records", len(rows))
    if language == "ru":
        return f"Найдено {total} записей. Первые результаты:\n{summary}"
    elif language == "uz":
        return f"{total} ta yozuv topildi. Dastlabki natijalar:\n{summary}"
    return f"{total} records found:\n{summary}"
