"""Bot tests: formatting is pure; handler is exercised with a fake Message."""

import asyncio
from types import SimpleNamespace

import pytest

from app.api.schemas import AnswerStatus, AskResponse, EvidenceMetadata, QueryResult
from app.bot import handlers
from app.bot.formatting import SAFE_LIMIT, format_response, format_table
from app.core.question_processor import QuestionProcessor


def _resp(rows, cols, status=AnswerStatus.SUCCESS, verified=True, lang="ru", answer="Ответ <b>&"):
    return AskResponse(
        status=status, language=lang, answer=answer, verified=verified,
        evidence=EvidenceMetadata(source_table="deals", period="2025", aggregation_type="SUM(amount_uzs)",
                                  matching_records=len(rows), query_execution_time_ms=12.3),
        query_result=QueryResult(columns=cols, rows=rows, row_count=len(rows),
                                 execution_time_ms=12.3, sql="SELECT 1", params=[]),
    )


def test_html_is_escaped():
    msg = format_response(_resp([[1]], ["n"]))[0]
    assert "&lt;b&gt;&amp;" in msg and "<b>&" not in msg.split("<i>")[0]


def test_single_cell_has_no_table():
    assert format_table(["n"], [[5]]) == ""


def test_table_truncates_and_notes_remaining():
    rows = [[f"product {i}", i * 1.5] for i in range(25)]
    t = format_table(["product", "total"], rows, "ru")
    assert t.startswith("<pre>") and t.count("\n") <= 14
    assert "10 из 25" in t


def test_long_message_is_split_under_limit():
    rows = [["x" * 40, 1.0]] * 10
    resp = _resp(rows, ["a", "b"], answer="я" * 3000)
    for chunk in format_response(resp):
        assert len(chunk) <= 4096


def test_refusal_is_flagged_and_has_no_evidence_block():
    resp = _resp([], [], status=AnswerStatus.NO_DATA, verified=False, lang="uz", answer="Maʼlumot topilmadi.")
    out = "\n".join(format_response(resp))
    assert "tasdiqlanmagan" in out and "Asos" not in out


class FakeMessage:
    def __init__(self, text):
        self.text = text
        self.chat = SimpleNamespace(id=1)
        self.bot = SimpleNamespace(send_chat_action=self._noop)
        self.sent = []

    async def _noop(self, *a, **k):
        return None

    async def answer(self, text, **kw):
        self.sent.append(text)


@pytest.fixture
def bot_processor(synthetic_db, monkeypatch):
    proc = QuestionProcessor(db=synthetic_db)
    monkeypatch.setattr(handlers, "_processor", proc)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)  # force deterministic heuristic path
    return proc


def run(coro):
    return asyncio.run(coro)


def test_count_question_ru(bot_processor):
    m = FakeMessage("Сколько сделок было в 2024 году?")
    run(handlers.on_question(m))
    assert any("6" in s for s in m.sent), m.sent
    assert any("Проверено" in s for s in m.sent)


def test_unsupported_question_is_refused_not_invented(bot_processor):
    m = FakeMessage("Какая погода завтра в Ташкенте?")
    run(handlers.on_question(m))
    out = " ".join(m.sent)
    assert "не поддерживается" in out or "не найдены" in out
    assert "Проверено" not in out


def test_too_long_question(bot_processor):
    m = FakeMessage("а" * 501)
    run(handlers.on_question(m))
    assert "500" in m.sent[0]


def test_singular_question_returns_single_row(bot_processor):
    r = bot_processor.process("Какой товар имел наибольший объём торгов в 2025 году?")
    assert r.status == AnswerStatus.SUCCESS
    assert r.query_result.row_count == 1
    assert r.query_result.rows[0][0] == "Хлопок"  # synthetic data: Хлопок has the larger 2025 volume


def test_top_n_explicit(bot_processor):
    r = bot_processor.process("Топ-2 товара по объёму в 2025 году, какой товар больше всего")
    assert r.query_result.row_count == 2


def test_evidence_has_plain_aggregation_name(bot_processor):
    r = bot_processor.process("Сколько сделок было в 2024 году?")
    assert r.evidence.aggregation_type == "COUNT(*)"
