from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.core.config import Settings
from taskbot.domain.enums import Role
from taskbot.telegram.keyboards import sync_join_keyboard
from taskbot.telegram.messages import render_done_today, render_hourly_summary
from taskbot.services.notifications import send_occurrence_card
from taskbot.repositories.tasks import (
    generate_occurrences_for_workspace,
    get_users_by_ids,
    list_today_done_occurrences,
    list_today_occurrences,
    list_today_occurrences_for_summary,
)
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


@router.message(Command("join"))
async def join_group(message: Message, session: AsyncSession) -> None:
    if message.from_user is None:
        return

    workspace = await get_workspace_by_chat_id(session, message.chat.id)
    if workspace is None:
        await message.answer("Спершу адмін має запустити /setup у цій групі.")
        return

    user = await upsert_user(session, message.from_user)
    await ensure_membership(session, workspace=workspace, user=user)
    await message.answer("Готово, я додав тебе до списку учасників для задач.")


@router.message(Command("sync"))
async def sync_group(message: Message, bot: Bot, session: AsyncSession) -> None:
    if message.from_user is None:
        return

    workspace = await get_workspace_by_chat_id(session, message.chat.id)
    if workspace is None:
        await message.answer("Спершу адмін має запустити /setup у цій групі.")
        return

    caller = await upsert_user(session, message.from_user)
    await ensure_membership(session, workspace=workspace, user=caller)

    synced_admins = 0
    for admin in await bot.get_chat_administrators(message.chat.id):
        if admin.user.is_bot:
            continue
        user = await upsert_user(session, admin.user)
        await ensure_membership(session, workspace=workspace, user=user, role=Role.ADMIN)
        synced_admins += 1

    await message.answer(
        "Я синхронізував адмінів групи.\n\n"
        "Telegram не дає боту список усіх звичайних учасників групи, тому інші учасники "
        "мають один раз натиснути кнопку нижче або написати /join.",
        reply_markup=sync_join_keyboard(workspace.id),
    )
    if synced_admins:
        await message.answer(f"Синхронізовано адмінів: {synced_admins}.")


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
        await send_occurrence_card(
            bot,
            occurrence,
            message.chat.id,
            timezone=workspace.timezone,
        )


@router.message(Command("summary"))
async def summary_group(message: Message, session: AsyncSession, settings: Settings) -> None:
    workspace = await get_workspace_by_chat_id(session, message.chat.id)
    if workspace is None:
        await message.answer("Спершу запусти /setup у цій групі.")
        return

    await generate_occurrences_for_workspace(
        session,
        workspace=workspace,
        window_days=settings.occurrence_window_days,
    )
    occurrences = await list_today_occurrences_for_summary(session, workspace=workspace)
    text = render_hourly_summary(occurrences, "зараз", only_if_pending=False)
    await message.answer(text or "На сьогодні задач немає.", parse_mode="HTML")


@router.message(Command("done"))
async def done_group(message: Message, session: AsyncSession, settings: Settings) -> None:
    workspace = await get_workspace_by_chat_id(session, message.chat.id)
    if workspace is None:
        await message.answer("Спершу запусти /setup у цій групі.")
        return

    await generate_occurrences_for_workspace(
        session,
        workspace=workspace,
        window_days=settings.occurrence_window_days,
    )
    occurrences = await list_today_done_occurrences(session, workspace=workspace)
    completed_by_ids = list({item.completed_by_id for item in occurrences if item.completed_by_id})
    completed_by_users = await get_users_by_ids(session, completed_by_ids)
    completed_by = {user.id: user for user in completed_by_users}
    await message.answer(render_done_today(occurrences, completed_by), parse_mode="HTML")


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
