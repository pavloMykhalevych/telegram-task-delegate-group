from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from taskbot.telegram.callback_data import (
    assignee_callback,
    occurrence_callback,
    postpone_callback,
    workspace_callback,
)


def occurrence_actions_keyboard(occurrence_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Готово", callback_data=occurrence_callback(occurrence_id, "done"))
    builder.button(text="Перенести", callback_data=occurrence_callback(occurrence_id, "postpone"))
    builder.button(text="Скасувати на сьогодні", callback_data=occurrence_callback(occurrence_id, "skip"))
    builder.adjust(1)
    return builder.as_markup()


def undo_occurrence_keyboard(occurrence_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Відмінити", callback_data=occurrence_callback(occurrence_id, "undo"))
    return builder.as_markup()


def postpone_keyboard(occurrence_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="+1 год", callback_data=postpone_callback(occurrence_id, 60))
    builder.button(text="+3 год", callback_data=postpone_callback(occurrence_id, 180))
    builder.button(text="Завтра", callback_data=postpone_callback(occurrence_id, 1440))
    builder.adjust(3)
    return builder.as_markup()


def workspace_picker_keyboard(workspaces: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for workspace_id, title in workspaces:
        builder.button(text=title[:40], callback_data=workspace_callback(workspace_id))
    builder.adjust(1)
    return builder.as_markup()


def assignee_picker_keyboard(
    members: list[tuple[str, str]],
    selected_user_ids: set[str],
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for user_id, label in members:
        prefix = "✓ " if user_id in selected_user_ids else ""
        builder.button(text=f"{prefix}{label[:34]}", callback_data=assignee_callback(user_id))
    builder.button(text="Готово", callback_data="assignees:done")
    builder.adjust(1)
    return builder.as_markup()


def schedule_type_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Одноразова", callback_data="newtask:schedule:once")
    builder.button(text="Щоденна", callback_data="newtask:schedule:daily")
    builder.button(text="Щотижнева", callback_data="newtask:schedule:weekly")
    builder.button(text="Custom cron", callback_data="newtask:schedule:custom")
    builder.adjust(2)
    return builder.as_markup()


def start_date_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Сьогодні", callback_data="newtask:start:today")
    builder.button(text="Завтра", callback_data="newtask:start:tomorrow")
    builder.button(text="Власна дата", callback_data="newtask:start:custom")
    builder.adjust(2, 1)
    return builder.as_markup()


def confirm_task_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Так", callback_data="newtask:confirm:yes")
    builder.button(text="Ні", callback_data="newtask:confirm:no")
    builder.adjust(2)
    return builder.as_markup()


def sync_join_keyboard(workspace_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Я в команді", callback_data=f"syncjoin:{workspace_id}")
    return builder.as_markup()
