from __future__ import annotations

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.telegram.callback_data import parse_occurrence_callback, parse_postpone_callback
from taskbot.domain.enums import OccurrenceStatus
from taskbot.telegram.keyboards import occurrence_actions_keyboard, postpone_keyboard, undo_occurrence_keyboard
from taskbot.telegram.messages import render_occurrence
from taskbot.domain.permissions import can_change_occurrence
from taskbot.repositories.tasks import (
    get_occurrence,
    is_stale_daily_occurrence,
    postpone_occurrence,
    reopen_occurrence,
    set_occurrence_status,
    task_assignee_ids,
)
from taskbot.repositories.users import upsert_user
from taskbot.repositories.workspaces import ensure_membership, get_membership, get_workspace_by_id
from taskbot.core.time_utils import local_today

router = Router(name="callbacks")


@router.callback_query(F.data.startswith("syncjoin:"))
async def sync_join_action(callback: CallbackQuery, session: AsyncSession) -> None:
    workspace_id = callback.data.removeprefix("syncjoin:")
    workspace = await get_workspace_by_id(session, workspace_id)
    if workspace is None:
        await callback.answer("Групу не знайдено", show_alert=True)
        return
    if callback.message is not None and callback.message.chat.id != workspace.telegram_chat_id:
        await callback.answer("Ця кнопка не для цього чату", show_alert=True)
        return

    user = await upsert_user(session, callback.from_user)
    await ensure_membership(session, workspace=workspace, user=user)
    await callback.answer("Готово, ти в списку учасників")


@router.callback_query(F.data.startswith("occ:"))
async def occurrence_action(callback: CallbackQuery, session: AsyncSession) -> None:
    parsed = parse_occurrence_callback(callback.data)
    actor = await upsert_user(session, callback.from_user)
    occurrence = await get_occurrence(session, parsed.occurrence_id)
    if occurrence is None:
        await callback.answer("Задачу не знайдено", show_alert=True)
        return
    workspace = await get_workspace_by_id(session, occurrence.workspace_id)
    if workspace is None:
        await callback.answer("Групу не знайдено", show_alert=True)
        return

    membership = await get_membership(
        session,
        workspace_id=occurrence.workspace_id,
        user_id=actor.id,
    )
    if not can_change_occurrence(
        role=membership.role if membership else None,
        is_assignee=actor.id in task_assignee_ids(occurrence.task),
    ):
        await callback.answer("Цю задачу може змінювати assignee або адмін.", show_alert=True)
        return

    if is_stale_daily_occurrence(occurrence, today=local_today(workspace.timezone)):
        if occurrence.status == OccurrenceStatus.PENDING:
            await set_occurrence_status(
                session,
                occurrence=occurrence,
                actor=actor,
                status=OccurrenceStatus.MISSED,
            )
        await _remove_occurrence_buttons(callback)
        await callback.answer("Це вчорашня щоденна задача. Вона вже закрита.", show_alert=True)
        return

    if parsed.action == "postpone":
        await callback.message.edit_reply_markup(reply_markup=postpone_keyboard(occurrence.id))
        await callback.answer("На коли перенести?")
        return
    if parsed.action == "done":
        await set_occurrence_status(
            session,
            occurrence=occurrence,
            actor=actor,
            status=OccurrenceStatus.DONE,
        )
        await _refresh_occurrence_message(
            callback,
            occurrence,
            done=True,
            timezone=workspace.timezone,
        )
        await callback.answer("Позначено виконаною")
        return
    if parsed.action == "skip":
        await set_occurrence_status(
            session,
            occurrence=occurrence,
            actor=actor,
            status=OccurrenceStatus.SKIPPED,
        )
        await _refresh_occurrence_message(
            callback,
            occurrence,
            done=True,
            timezone=workspace.timezone,
        )
        await callback.answer("Позначено: сьогодні не зроблю")
        return
    if parsed.action == "undo":
        await reopen_occurrence(session, occurrence=occurrence, actor=actor)
        await _refresh_occurrence_message(
            callback,
            occurrence,
            done=False,
            timezone=workspace.timezone,
        )
        await callback.answer("Повернув задачу в роботу")
        return

    await callback.answer("Невідома дія", show_alert=True)


@router.callback_query(F.data.startswith("post:"))
async def postpone_action(callback: CallbackQuery, session: AsyncSession) -> None:
    parsed = parse_postpone_callback(callback.data)
    actor = await upsert_user(session, callback.from_user)
    occurrence = await get_occurrence(session, parsed.occurrence_id)
    if occurrence is None:
        await callback.answer("Задачу не знайдено", show_alert=True)
        return
    workspace = await get_workspace_by_id(session, occurrence.workspace_id)
    if workspace is None:
        await callback.answer("Групу не знайдено", show_alert=True)
        return

    membership = await get_membership(
        session,
        workspace_id=occurrence.workspace_id,
        user_id=actor.id,
    )
    if not can_change_occurrence(
        role=membership.role if membership else None,
        is_assignee=actor.id in task_assignee_ids(occurrence.task),
    ):
        await callback.answer("Цю задачу може змінювати assignee або адмін.", show_alert=True)
        return

    if is_stale_daily_occurrence(occurrence, today=local_today(workspace.timezone)):
        if occurrence.status == OccurrenceStatus.PENDING:
            await set_occurrence_status(
                session,
                occurrence=occurrence,
                actor=actor,
                status=OccurrenceStatus.MISSED,
            )
        await _remove_occurrence_buttons(callback)
        await callback.answer("Це вчорашня щоденна задача. Вона вже закрита.", show_alert=True)
        return

    await postpone_occurrence(
        session,
        occurrence=occurrence,
        actor=actor,
        minutes=parsed.minutes,
        timezone=workspace.timezone,
    )
    await _refresh_occurrence_message(
        callback,
        occurrence,
        done=False,
        timezone=workspace.timezone,
    )
    await callback.answer("Задачу перенесено")


async def _refresh_occurrence_message(
    callback: CallbackQuery,
    occurrence,
    *,
    done: bool,
    timezone: str,
) -> None:
    if callback.message is None:
        return
    await callback.message.edit_text(
        render_occurrence(occurrence, timezone=timezone),
        reply_markup=undo_occurrence_keyboard(occurrence.id) if done else occurrence_actions_keyboard(occurrence.id),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def _remove_occurrence_buttons(callback: CallbackQuery) -> None:
    if callback.message is None:
        return
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except TelegramBadRequest:
        return
