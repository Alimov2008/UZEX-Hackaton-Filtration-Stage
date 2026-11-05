"""aiogram handlers. Thin transport layer over QuestionProcessor.

All reasoning (planning, entity resolution, SQL, validation) lives in app.core;
the bot only forwards text and renders the verified AskResponse.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from aiogram import F, Router
from aiogram.enums import ChatAction, ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from app.bot.formatting import format_response
from app.core.language_detector import detect_language
from app.core.question_processor import QuestionProcessor

log = logging.getLogger(__name__)
router = Router()

# The hackathon allows 90 s per answer; stop slightly before that.
ANSWER_TIMEOUT_S = 80
MAX_QUESTION_LEN = 500  # same limit as AskRequest

_processor: Optional[QuestionProcessor] = None
_processor_lock = asyncio.Lock()


async def get_processor() -> QuestionProcessor:
    global _processor
    async with _processor_lock:
        if _processor is None:
            _processor = await asyncio.to_thread(QuestionProcessor)
        return _processor


WELCOME = (
    "<b>UZEX Intelligence</b>\n\n"
    "Задайте вопрос о сделках биржи UZEX на русском или узбекском языке — "
    "я отвечу только на основе данных реестра и покажу, на чём основан ответ. "
    "Если данных нет, я прямо скажу об этом.\n\n"
    "UZEX birja bitimlari haqida rus yoki o‘zbek tilida savol bering — "
    "faqat reyestr maʼlumotlari asosida javob beraman va javob nimaga "
    "asoslanganini ko‘rsataman. Maʼlumot bo‘lmasa, buni ochiq aytaman.\n\n"
    "<i>Примеры / Misollar:</i>\n"
    "• Сколько сделок было в 2024 году?\n"
    "• 2025-yilda eng ko‘p sotilgan mahsulot qaysi?\n"
    "• Какой участник заключил больше всего сделок в 2024 году?"
)

BUSY = {
    "ru": "Не удалось ответить за отведённое время. Попробуйте уточнить вопрос.",
    "uz": "Belgilangan vaqtda javob topilmadi. Savolni aniqlashtirib ko‘ring.",
}
ERROR = {
    "ru": "Произошла внутренняя ошибка. Попробуйте переформулировать вопрос.",
    "uz": "Ichki xatolik yuz berdi. Savolni qayta shakllantiring.",
}
TOO_LONG = "Вопрос слишком длинный (макс. 500 символов) / Savol juda uzun (maks. 500 belgi)."
TEXT_ONLY = "Отправьте вопрос текстом / Savolni matn ko‘rinishida yuboring."


@router.message(CommandStart())
@router.message(Command("help"))
async def cmd_start(message: Message) -> None:
    await message.answer(WELCOME, parse_mode=ParseMode.HTML)


@router.message(F.text)
async def on_question(message: Message) -> None:
    question = (message.text or "").strip()
    if not question:
        return
    if len(question) > MAX_QUESTION_LEN:
        await message.answer(TOO_LONG)
        return

    language = detect_language(question)
    lang_key = "uz" if language == "uz" else "ru"
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)

    try:
        processor = await get_processor()
        response = await asyncio.wait_for(
            asyncio.to_thread(processor.process, question), timeout=ANSWER_TIMEOUT_S
        )
    except asyncio.TimeoutError:
        log.warning("timeout for question: %r", question)
        await message.answer(BUSY[lang_key])
        return
    except Exception:  # never leak a traceback / invented answer to the user
        log.exception("processing failed for question: %r", question)
        await message.answer(ERROR[lang_key])
        return

    for chunk in format_response(response):
        await message.answer(chunk, parse_mode=ParseMode.HTML)


@router.message()
async def on_other(message: Message) -> None:
    await message.answer(TEXT_ONLY)
