from __future__ import annotations

from datetime import UTC, datetime

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.keyboards import occurrence_actions_keyboard
from taskbot.messages import render_hourly_summary, render_occurrence, render_today_digest
from taskbot.models import TaskOccurrence, Workspace
from taskbot.reminders import reminder_decision
from taskbot.repositories.tasks import list_today_occurrences, list_today_occurrences_for_summary
from taskbot.time_utils import local_now


async def send_occurrence_card(bot: Bot, occurrence: TaskOccurrence, chat_id: int) -> None:
    await delete_occurrence_card(bot, occurrence, chat_id)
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

    await delete_occurrence_card(bot, occurrence, chat_id)
    message = await bot.send_message(
        chat_id=chat_id,
        text=f"Нагадування ({decision.reason}):\n\n{render_occurrence(occurrence)}",
        reply_markup=occurrence_actions_keyboard(occurrence.id),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )
    occurrence.group_message_id = message.message_id
    occurrence.last_reminded_at = now
    return True


async def maybe_send_hourly_summary(
    session: AsyncSession,
    bot: Bot,
    *,
    workspace: Workspace,
    sent_keys: set[tuple[str, str]],
) -> bool:
    now = local_now(workspace.timezone)
    if now.minute < 55:
        return False

    summary_key = (workspace.id, now.strftime("%Y-%m-%d-%H"))
    if summary_key in sent_keys:
        return False

    occurrences = await list_today_occurrences_for_summary(session, workspace=workspace)
    text = render_hourly_summary(occurrences, now.strftime("%H:%M"))
    sent_keys.add(summary_key)
    if text is None:
        return False

    await bot.send_message(
        chat_id=workspace.telegram_chat_id,
        text=text,
        parse_mode="HTML",
        disable_web_page_preview=True,
    )
    return True


async def delete_occurrence_card(
    bot: Bot,
    occurrence: TaskOccurrence,
    chat_id: int,
) -> None:
    if occurrence.group_message_id is None:
        return
    try:
        await bot.delete_message(chat_id=chat_id, message_id=occurrence.group_message_id)
    except TelegramBadRequest:
        pass
    occurrence.group_message_id = None
