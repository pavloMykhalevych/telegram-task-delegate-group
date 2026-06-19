from __future__ import annotations

from datetime import UTC, datetime

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.telegram.keyboards import occurrence_actions_keyboard
from taskbot.telegram.messages import render_hourly_summary, render_occurrence, render_today_digest
from taskbot.domain.models import TaskOccurrence, Workspace
from taskbot.domain.reminders import reminder_decision
from taskbot.repositories.tasks import list_today_occurrences, list_today_occurrences_for_summary
from taskbot.core.time_utils import local_now

SCHEDULED_SUMMARY_HOURS = {12, 22}
SUMMARY_SEND_WINDOW_MINUTES = 5


async def send_occurrence_card(
    bot: Bot,
    occurrence: TaskOccurrence,
    chat_id: int,
    *,
    timezone: str,
) -> None:
    await delete_occurrence_card(bot, occurrence, chat_id)
    message = await bot.send_message(
        chat_id=chat_id,
        text=render_occurrence(occurrence, timezone=timezone),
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
        text=render_today_digest(occurrences, timezone=workspace.timezone),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def maybe_send_reminder(
    bot: Bot,
    occurrence: TaskOccurrence,
    *,
    chat_id: int,
    timezone: str,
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
        text=f"Нагадування ({decision.reason}):\n\n"
        f"{render_occurrence(occurrence, timezone=timezone)}",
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
    summary_label = scheduled_summary_label(now)
    if summary_label is None:
        return False

    summary_key = (workspace.id, f"{now:%Y-%m-%d}-{summary_label}")
    if summary_key in sent_keys:
        return False

    occurrences = await list_today_occurrences_for_summary(session, workspace=workspace)
    text = render_hourly_summary(occurrences, summary_label)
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


def scheduled_summary_label(now: datetime) -> str | None:
    if now.hour not in SCHEDULED_SUMMARY_HOURS:
        return None
    if now.minute > SUMMARY_SEND_WINDOW_MINUTES:
        return None
    return f"{now.hour:02d}:00"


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
