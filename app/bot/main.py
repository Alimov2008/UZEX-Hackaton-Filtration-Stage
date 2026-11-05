"""Telegram bot entry point (long polling).

    TELEGRAM_BOT_TOKEN=... python -m app.bot.main
"""

import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from dotenv import load_dotenv

load_dotenv()

from app.bot.handlers import get_processor, router  # noqa: E402


async def run() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set (get one from @BotFather).")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(router)

    await get_processor()  # warm up DB + entity caches before the first user message
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
