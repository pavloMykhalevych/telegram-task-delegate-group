from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from taskbot.callback_data import occurrence_callback, postpone_callback, workspace_callback


def occurrence_actions_keyboard(occurrence_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Готово", callback_data=occurrence_callback(occurrence_id, "done"))
    builder.button(text="Перенести", callback_data=occurrence_callback(occurrence_id, "postpone"))
    builder.button(text="Сьогодні не зроблю", callback_data=occurrence_callback(occurrence_id, "skip"))
    builder.adjust(1)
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


def schedule_type_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Одноразова", callback_data="newtask:schedule:once")
    builder.button(text="Щоденна", callback_data="newtask:schedule:daily")
    builder.button(text="Щотижнева", callback_data="newtask:schedule:weekly")
    builder.button(text="Custom cron", callback_data="newtask:schedule:custom")
    builder.adjust(2)
    return builder.as_markup()
