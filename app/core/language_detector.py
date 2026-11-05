"""Language and intent detection for Uzbek / Russian questions.

Uses heuristics first (fast, zero-cost), then optionally LLM for hard cases.
"""

import re
from typing import Optional


UZBEK_INDICATORS = {
    # Uzbek-specific letters and common words
    "qancha", "qanday", "nechta", "necha", "qaysi", "kim", "nima",
    "soni", "jami", "yil", "oy", "eng", "koʻp", "kam", "birji",
    "bitim", "tovar", "mahsulot", "ishtirokchi", "sotuvchi", "xaridor",
    "broker", "shartnoma", "narx", "hajm", "solishtir", "yilda",
    "oyida", "yuqori", "past", "nechta", "miqdori", "summasi",
    # Uzbek letter patterns
    "oʻ", "gʻ", "qʻ", "sh", "ch",
}

RUSSIAN_INDICATORS = {
    # Russian-specific words
    "сколько", "какой", "какая", "какие", "который", "которая",
    "сделок", "сделка", "сделки", "товар", "товаров", "участник",
    "участников", "продавец", "покупатель", "брокер", "контракт",
    "сумма", "объём", "объем", "количество", "средняя", "среднее",
    "наибольший", "наименьший", "больше", "меньше", "года", "году",
    "самый", "самая", "максимальный", "минимальный", "итого",
    "всего", "топ", "рейтинг", "сравни", "покажи", "найди",
}

# Uzbek Cyrillic characters that appear in modern texts
UZBEK_SPECIAL_CHARS = set("ʻʼ")
# Russian Cyrillic chars (Э is rare in Uzbek Cyrillic)
RUSSIAN_CYRILLIC = set("ёъыэ")


def detect_language(text: str) -> str:
    """Returns 'uz' for Uzbek, 'ru' for Russian, 'en' for English.

    Uses fast heuristic rules — no network required.
    """
    if not text:
        return "ru"

    text_lower = text.lower()
    words = set(re.findall(r"[a-zA-Zа-яёА-ЯЁa-zA-Z\u0400-\u04ff]+", text_lower))

    # Check for Uzbek-specific characters
    if any(c in text for c in UZBEK_SPECIAL_CHARS):
        return "uz"

    # Check for Russian-specific characters
    if any(c in text_lower for c in RUSSIAN_CYRILLIC):
        return "ru"

    # Word-level matching
    uz_score = len(words & UZBEK_INDICATORS)
    ru_score = len(words & RUSSIAN_INDICATORS)

    if uz_score > ru_score:
        return "uz"
    if ru_score > uz_score:
        return "ru"

    # Check for Cyrillic vs Latin
    cyrillic_count = sum(1 for c in text if "\u0400" <= c <= "\u04ff")
    latin_count = sum(1 for c in text if c.isalpha() and c.isascii())

    if cyrillic_count > 0:
        return "ru"  # default Cyrillic = Russian
    if latin_count > 0:
        return "uz"  # default Latin = Uzbek

    return "ru"  # fallback


def extract_year(text: str) -> Optional[int]:
    """Extracts a 4-digit year from text (2022-2026)."""
    matches = re.findall(r"\b(202[2-6])\b", text)
    return int(matches[0]) if matches else None


def extract_year_range(text: str) -> Optional[tuple[int, int]]:
    """Extracts a year range like '2024 va 2025' or '2024 и 2025'."""
    matches = re.findall(r"\b(202[2-6])\b", text)
    if len(matches) >= 2:
        return int(matches[0]), int(matches[-1])
    return None


def extract_month(text: str) -> Optional[int]:
    """Extracts a month number 1-12 from text."""
    # Uzbek month names
    uz_months = {
        "yanvar": 1, "fevral": 2, "mart": 3, "aprel": 4,
        "may": 5, "iyun": 6, "iyul": 7, "avgust": 8,
        "sentabr": 9, "oktabr": 10, "noyabr": 11, "dekabr": 12,
    }
    # Russian month names (genitive)
    ru_months = {
        "январ": 1, "феврал": 2, "март": 3, "апрел": 4,
        "май": 5, "маю": 5, "июн": 6, "июл": 7, "август": 8,
        "сентябр": 9, "октябр": 10, "ноябр": 11, "декабр": 12,
    }
    text_lower = text.lower()
    for name, num in {**uz_months, **ru_months}.items():
        if name in text_lower:
            return num

    # Numeric month pattern like "2024-05"
    matches = re.findall(r"\b(202[2-6])[-/](0?[1-9]|1[0-2])\b", text)
    if matches:
        return int(matches[0][1])
    return None


def extract_limit(text: str) -> int:
    """Extracts a Top-N limit value from text, defaulting to 10."""
    matches = re.findall(r"(?:top|топ|eng ko[ʻ']p|sarl[ao]sh)\s*(\d+)", text.lower())
    if matches:
        return int(matches[0])
    # Also match "5 ta", "10 та"
    matches = re.findall(r"\b(\d+)\s*(?:ta|та|tа)\b", text.lower())
    if matches:
        n = int(matches[0])
        if 1 <= n <= 100:
            return n
    return 10


SINGULAR_MARKERS = (
    "какой", "какая", "какое", "кто", "самый", "самая", "самое",
    "qaysi", "kim ", "kim?", "eng ",
)
RANKING_MARKERS = ("top", "топ", "рейтинг", "reyting", "список", "перечисл", "ro'yxat", "roʻyxat", "какие", "qaysilar")


def resolve_top_limit(text: str) -> int:
    """Row limit for ranking questions.

    - explicit "top 5" / "топ-5" / "5 ta" -> that number
    - singular question ("какой товар…", "qaysi mahsulot…") -> 1
    - otherwise -> 10
    """
    t = text.lower()
    m = re.search(r"(?:top|топ)[\s\-]*(\d+)", t)
    if m:
        return max(1, min(int(m.group(1)), 100))
    m = re.search(r"\b(\d+)\s*(?:ta|та|tа)\b", t)
    if m and 1 <= int(m.group(1)) <= 100:
        return int(m.group(1))
    if any(w in t for w in RANKING_MARKERS):
        return 10
    if any(w in t for w in SINGULAR_MARKERS):
        return 1
    return 10


def extract_half_year(text: str) -> Optional[str]:
    """Detects first / second half-year reference."""
    text_lower = text.lower()
    if any(w in text_lower for w in ["birinchi yar", "first half", "1-yar", "первое пол"]):
        return "H1"
    if any(w in text_lower for w in ["ikkinchi yar", "second half", "2-yar", "второе пол"]):
        return "H2"
    return None
