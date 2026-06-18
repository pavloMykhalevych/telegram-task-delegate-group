from __future__ import annotations

from datetime import UTC, datetime

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.keyboards import occurrence_actions_keyboard
from taskbot.messages import render_occurrence, render_today_digest
from taskbot.models import TaskOccurrence, Workspace
from taskbot.reminders import reminder_decision
from taskbot.repositories.tasks import list_today_occurrences


async def send_occurrence_card(bot: Bot, occurrence: TaskOccurrence, chat_id: int) -> None:
    message = await bot.send_message(
        chat_id=chat_id,
        text=render_occurrence(occurrence),
        reply_markup=occurrence_actions_keyboard(occurrence.id),
        parse_mode="HTML",
    )
    occurrence.group_message_id = message.message_id


async def send_today_digest(
    session: AsyncSession,
    bot: Bot,
    *,
    workspace: Workspace,
) -> None:
    occurrences = await list_today_occurrences(session, workspace=workspace)
    await bot.send_message(
        chat_id=workspace.telegram_chat_id,
        text=render_today_digest(occurrences),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def maybe_send_reminder(
    bot: Bot,
    occurrence: TaskOccurrence,
    *,
    chat_id: int,
    now: datetime | None = None,
) -> bool:
    now = now or datetime.now(UTC)
    decision = reminder_decision(
        due_at=occurrence.due_at,
        status=occurrence.status,
        now=now,
        last_reminded_at=occurrence.last_reminded_at,
    )
    if not decision.should_send:
        return False

    await bot.send_message(
        chat_id=chat_id,
        text=f"Нагадування ({decision.reason}):\n\n{render_occurrence(occurrence)}",
        reply_markup=occurrence_actions_keyboard(occurrence.id),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )
    occurrence.last_reminded_at = now
    return True
