from __future__ import annotations

import logging
import os

from aiogram import Bot
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from taskbot.entrypoints.bot import ALLOWED_UPDATES, build_dispatcher
from taskbot.core.config import get_settings
from taskbot.core.db import close_db, create_schema, init_db


async def build_webhook_app() -> web.Application:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    if not settings.webhook_url:
        raise RuntimeError("WEBHOOK_URL is required for webhook mode")

    init_db(settings)
    if settings.create_schema_on_start:
        await create_schema()

    bot = Bot(token=settings.telegram_bot_token)
    dispatcher = build_dispatcher(settings)
    await bot.set_webhook(
        settings.webhook_url,
        secret_token=settings.webhook_secret,
        allowed_updates=ALLOWED_UPDATES,
    )

    app = web.Application()
    app["bot"] = bot
    SimpleRequestHandler(
        dispatcher=dispatcher,
        bot=bot,
        secret_token=settings.webhook_secret,
    ).register(app, path="/webhook")
    setup_application(app, dispatcher, bot=bot)
    app.on_shutdown.append(_shutdown)
    return app


async def _shutdown(app: web.Application) -> None:
    bot = app.get("bot")
    if bot is not None:
        await bot.session.close()
    await close_db()


def run_webhook() -> None:
    web.run_app(build_webhook_app(), host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
