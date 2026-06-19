from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from taskbot.core.config import Settings, get_settings
from taskbot.core.db import close_db, create_schema, init_db
from taskbot.core.middleware import DbSessionMiddleware
from taskbot.routers import include_routers

ALLOWED_UPDATES = ["message", "callback_query", "my_chat_member", "chat_member"]


def build_dispatcher(settings: Settings) -> Dispatcher:
    dispatcher = Dispatcher(storage=MemoryStorage(), settings=settings)
    dispatcher.update.outer_middleware(DbSessionMiddleware())
    include_routers(dispatcher)
    return dispatcher


async def main_polling() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    init_db(settings)
    if settings.create_schema_on_start:
        await create_schema()

    bot = Bot(token=settings.telegram_bot_token)
    dispatcher = build_dispatcher(settings)

    try:
        await dispatcher.start_polling(bot, allowed_updates=ALLOWED_UPDATES)
    finally:
        await bot.session.close()
        await close_db()


def run_polling() -> None:
    asyncio.run(main_polling())
