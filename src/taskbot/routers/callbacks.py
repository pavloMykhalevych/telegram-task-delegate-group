from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.callback_data import parse_occurrence_callback, parse_postpone_callback
from taskbot.enums import OccurrenceStatus
from taskbot.keyboards import occurrence_actions_keyboard, postpone_keyboard
from taskbot.messages import render_occurrence
from taskbot.permissions import can_change_occurrence
from taskbot.repositories.tasks import (
    get_occurrence,
    postpone_occurrence,
    set_occurrence_status,
    task_assignee_ids,
)
from taskbot.repositories.users import upsert_user
from taskbot.repositories.workspaces import get_membership

router = Router(name="callbacks")


@router.callback_query(F.data.startswith("occ:"))
async def occurrence_action(callback: CallbackQuery, session: AsyncSession) -> None:
    parsed = parse_occurrence_callback(callback.data)
    actor = await upsert_user(session, callback.from_user)
    occurrence = await get_occurrence(session, parsed.occurrence_id)
    if occurrence is None:
        await callback.answer("Задачу не знайдено", show_alert=True)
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
        await _refresh_occurrence_message(callback, occurrence)
        await callback.answer("Позначено виконаною")
        return
    if parsed.action == "skip":
        await set_occurrence_status(
            session,
            occurrence=occurrence,
            actor=actor,
            status=OccurrenceStatus.SKIPPED,
        )
        await _refresh_occurrence_message(callback, occurrence)
        await callback.answer("Позначено: сьогодні не зроблю")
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

    await postpone_occurrence(
        session,
        occurrence=occurrence,
        actor=actor,
        minutes=parsed.minutes,
    )
    await _refresh_occurrence_message(callback, occurrence)
    await callback.answer("Задачу перенесено")


async def _refresh_occurrence_message(callback: CallbackQuery, occurrence) -> None:
    if callback.message is None:
        return
    await callback.message.edit_text(
        render_occurrence(occurrence),
        reply_markup=occurrence_actions_keyboard(occurrence.id),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )
