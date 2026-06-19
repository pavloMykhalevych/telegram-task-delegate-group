from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from aiogram import Bot
from taskbot.core.config import get_settings
from taskbot.core.db import close_db, create_schema, init_db, session_scope
from taskbot.domain.models import Workspace
from taskbot.repositories.workspaces import list_workspaces
from taskbot.services.notifications import (
    delete_occurrence_card,
    maybe_send_hourly_summary,
    maybe_send_reminder,
)
from taskbot.repositories.tasks import (
    expire_stale_daily_occurrences,
    generate_occurrences_for_workspace,
    list_due_reminders,
)

logger = logging.getLogger(__name__)
sent_hourly_summary_keys: set[tuple[str, str]] = set()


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
            expired_occurrences = await expire_stale_daily_occurrences(
                session,
                workspace=workspace,
            )
            for occurrence in expired_occurrences:
                await delete_occurrence_card(bot, occurrence, workspace.telegram_chat_id)
            if expired_occurrences:
                logger.info(
                    "expired_stale_daily_occurrences",
                    extra={"workspace_id": workspace.id, "count": len(expired_occurrences)},
                )

            created_count = await generate_occurrences_for_workspace(
                session,
                workspace=workspace,
                window_days=settings.occurrence_window_days,
            )
            if created_count:
                logger.info("generated_occurrences", extra={"workspace_id": workspace.id, "count": created_count})
            summary_sent = await maybe_send_hourly_summary(
                session,
                bot,
                workspace=workspace,
                sent_keys=sent_hourly_summary_keys,
            )
            if summary_sent:
                logger.info("sent_hourly_summary", extra={"workspace_id": workspace.id})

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
                timezone=workspace.timezone,
                now=now,
            )
            if sent:
                logger.info("sent_reminder", extra={"occurrence_id": occurrence.id})


def run_worker() -> None:
    asyncio.run(main_worker())
