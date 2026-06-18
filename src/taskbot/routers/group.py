from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.config import Settings
from taskbot.services.notifications import send_occurrence_card
from taskbot.repositories.tasks import generate_occurrences_for_workspace, list_today_occurrences
from taskbot.repositories.users import upsert_user
from taskbot.repositories.workspaces import (
    ensure_membership,
    get_workspace_by_chat_id,
    setup_workspace,
    user_is_chat_admin,
)

router = Router(name="group")
router.message.filter(F.chat.type.in_({"group", "supergroup"}))


@router.message(Command("setup"))
async def setup_group(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if message.from_user is None:
        return
    if not await user_is_chat_admin(bot, message.chat.id, message.from_user.id):
        await message.answer("Тільки адмін групи може запустити /setup.")
        return

    owner = await upsert_user(session, message.from_user)
    workspace, created = await setup_workspace(
        session,
        settings=settings,
        chat=message.chat,
        owner=owner,
    )
    verb = "створено" if created else "оновлено"
    await message.answer(
        f"Workspace {verb}: {workspace.title}\n"
        "Тепер учасники можуть написати мені /start у приват і створювати задачі через /task."
    )


@router.message(Command("task"))
async def task_from_group(message: Message, bot: Bot, session: AsyncSession) -> None:
    workspace = await get_workspace_by_chat_id(session, message.chat.id)
    if workspace is None:
        await message.answer("Спершу запусти /setup у цій групі.")
        return
    if message.from_user is not None:
        user = await upsert_user(session, message.from_user)
        await ensure_membership(session, workspace=workspace, user=user)

    bot_user = await bot.get_me()
    url = f"https://t.me/{bot_user.username}?start=task_{message.chat.id}"
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Створити задачу", url=url)]]
    )
    await message.answer(
        "Створення задачі відкриється в приватному чаті, щоб не засмічувати групу.",
        reply_markup=keyboard,
    )


@router.message(Command("today"))
async def today_group(message: Message, bot: Bot, session: AsyncSession, settings: Settings) -> None:
    workspace = await get_workspace_by_chat_id(session, message.chat.id)
    if workspace is None:
        await message.answer("Спершу запусти /setup у цій групі.")
        return

    await generate_occurrences_for_workspace(
        session,
        workspace=workspace,
        window_days=settings.occurrence_window_days,
    )
    occurrences = await list_today_occurrences(session, workspace=workspace)
    if not occurrences:
        await message.answer("На сьогодні активних задач немає.")
        return

    await message.answer(f"Задачі на сьогодні: {len(occurrences)}")
    for occurrence in occurrences:
        await send_occurrence_card(bot, occurrence, message.chat.id)


@router.message(Command("settings"))
async def settings_group(message: Message, session: AsyncSession) -> None:
    workspace = await get_workspace_by_chat_id(session, message.chat.id)
    if workspace is None:
        await message.answer("Спершу запусти /setup у цій групі.")
        return
    await message.answer(
        f"Timezone: {workspace.timezone}\n"
        f"Денний дайджест: {workspace.daily_digest_time.strftime('%H:%M')}\n"
        "Редагування налаштувань буде в наступній ітерації."
    )
