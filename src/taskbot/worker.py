from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from aiogram import Bot
from taskbot.config import get_settings
from taskbot.db import close_db, create_schema, init_db, session_scope
from taskbot.models import Workspace
from taskbot.repositories.workspaces import list_workspaces
from taskbot.services.notifications import maybe_send_reminder
from taskbot.repositories.tasks import generate_occurrences_for_workspace, list_due_reminders

logger = logging.getLogger(__name__)


async def main_worker() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    init_db(settings)
    if settings.create_schema_on_start:
        await create_schema()

    bot = Bot(token=settings.telegram_bot_token)
    try:
        while True:
            await run_worker_tick(bot)
            await asyncio.sleep(settings.reminder_poll_seconds)
    finally:
        await bot.session.close()
        await close_db()


async def run_worker_tick(bot: Bot) -> None:
    settings = get_settings()
    now = datetime.now(UTC)

    async with session_scope() as session:
        workspaces = await list_workspaces(session)

        for workspace in workspaces:
            created_count = await generate_occurrences_for_workspace(
                session,
                workspace=workspace,
                window_days=settings.occurrence_window_days,
            )
            if created_count:
                logger.info("generated_occurrences", extra={"workspace_id": workspace.id, "count": created_count})

        reminders = await list_due_reminders(session, now=now)
        workspace_by_id = {workspace.id: workspace for workspace in workspaces}
        for occurrence in reminders:
            workspace = workspace_by_id.get(occurrence.workspace_id)
            if workspace is None:
                workspace = await session.get(Workspace, occurrence.workspace_id)
            if workspace is None:
                continue
            sent = await maybe_send_reminder(
                bot,
                occurrence,
                chat_id=workspace.telegram_chat_id,
                now=now,
            )
            if sent:
                logger.info("sent_reminder", extra={"occurrence_id": occurrence.id})


def run_worker() -> None:
    asyncio.run(main_worker())
