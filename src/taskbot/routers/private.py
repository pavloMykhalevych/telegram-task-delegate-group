from __future__ import annotations

from datetime import date

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.enums import RecurrenceType
from taskbot.keyboards import schedule_type_keyboard, workspace_picker_keyboard
from taskbot.models import User, Workspace
from taskbot.schedules import parse_date, parse_time, parse_weekdays
from taskbot.repositories.tasks import create_task, generate_occurrences_for_task
from taskbot.repositories.users import find_user_by_username, upsert_user
from taskbot.repositories.workspaces import (
    get_workspace_by_chat_id,
    ensure_membership,
    list_user_workspaces,
    list_workspace_members,
)

router = Router(name="private")
router.message.filter(F.chat.type == "private")


class NewTask(StatesGroup):
    title = State()
    description = State()
    assignees = State()
    schedule_type = State()
    due_time = State()
    starts_on = State()
    weekly_rule = State()
    custom_rule = State()
    confirm = State()


@router.message(CommandStart())
async def start_private(
    message: Message,
    bot: Bot,
    command: CommandObject,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    user = await upsert_user(session, message.from_user)
    payload = command.args or ""

    if payload.startswith("task_"):
        chat_id = int(payload.removeprefix("task_"))
        workspace = await get_workspace_by_chat_id(session, chat_id)
        if workspace is None:
            await message.answer("Я ще не бачу цю групу. Спершу запусти /setup у групі.")
            return
        if await _is_active_chat_member(bot, chat_id, message.from_user.id):
            await ensure_membership(session, workspace=workspace, user=user)
        await _begin_task_flow(message, state, workspace)
        return

    workspaces = await list_user_workspaces(session, user)
    if workspaces:
        await message.answer(
            "Привіт! Я готовий допомагати з задачами. Натисни /task, щоб створити задачу."
        )
    else:
        await message.answer(
            "Привіт! Додай мене в Telegram-групу, зроби адміном і запусти там /setup."
        )


@router.message(Command("task"))
async def task_private(message: Message, session: AsyncSession, state: FSMContext) -> None:
    user = await upsert_user(session, message.from_user)
    workspaces = await list_user_workspaces(session, user)

    if not workspaces:
        await message.answer("Поки немає групи. Додай мене в групу й запусти там /setup.")
        return
    if len(workspaces) == 1:
        await _begin_task_flow(message, state, workspaces[0])
        return

    await message.answer(
        "Для якої групи створити задачу?",
        reply_markup=workspace_picker_keyboard([(workspace.id, workspace.title) for workspace in workspaces]),
    )


@router.callback_query(F.data.startswith("ws:"))
async def pick_workspace(callback: CallbackQuery, session: AsyncSession, state: FSMContext) -> None:
    _, workspace_id, action = callback.data.split(":", maxsplit=2)
    if action != "task":
        await callback.answer("Невідома дія", show_alert=True)
        return

    workspaces = await list_user_workspaces(session, await upsert_user(session, callback.from_user))
    workspace = next((item for item in workspaces if item.id == workspace_id), None)
    if workspace is None:
        await callback.answer("Немає доступу до цієї групи", show_alert=True)
        return

    await callback.answer()
    await _begin_task_flow(callback.message, state, workspace)


@router.message(NewTask.title)
async def task_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if len(title) < 3:
        await message.answer("Назва має бути хоча б 3 символи.")
        return
    await state.update_data(title=title)
    await state.set_state(NewTask.description)
    await message.answer("Опис задачі? Напиши '-' якщо опис не потрібен.")


@router.message(NewTask.description)
async def task_description(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    await state.update_data(description=None if raw == "-" else raw)
    await state.set_state(NewTask.assignees)
    await message.answer("На кого назначити? Напиши 'me' або username через кому, наприклад @pavlo,@ira.")


@router.message(NewTask.assignees)
async def task_assignees(message: Message, session: AsyncSession, state: FSMContext) -> None:
    data = await state.get_data()
    workspace_id = data["workspace_id"]
    creator = await upsert_user(session, message.from_user)
    raw_assignees = [part.strip() for part in (message.text or "").split(",") if part.strip()]
    assignees: list[User] = []

    for raw in raw_assignees:
        if raw.lower() in {"me", "я"}:
            assignees.append(creator)
            continue
        found = await find_user_by_username(session, raw)
        if found is not None:
            assignees.append(found)

    member_ids = {membership.user_id for membership in await list_workspace_members(session, workspace_id)}
    assignees = [user for user in assignees if user.id in member_ids]

    if not assignees:
        await message.answer("Не знайшов assignee в цій групі. Спробуй 'me' або username учасника.")
        return

    await state.update_data(assignee_ids=list({user.id for user in assignees}))
    await state.set_state(NewTask.schedule_type)
    await message.answer("Який розклад?", reply_markup=schedule_type_keyboard())


@router.callback_query(NewTask.schedule_type, F.data.startswith("newtask:schedule:"))
async def task_schedule_type(callback: CallbackQuery, state: FSMContext) -> None:
    recurrence = callback.data.split(":")[-1]
    await state.update_data(recurrence_type=recurrence)
    await state.set_state(NewTask.due_time)
    await callback.answer()
    await callback.message.answer("О котрій має бути виконано? Формат HH:MM, наприклад 09:30.")


@router.message(NewTask.due_time)
async def task_due_time(message: Message, state: FSMContext) -> None:
    try:
        due_time = parse_time(message.text or "")
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.update_data(due_time=due_time.isoformat(timespec="minutes"))
    await state.set_state(NewTask.starts_on)
    await message.answer("З якої дати почати? YYYY-MM-DD, 'сьогодні' або 'завтра'.")


@router.message(NewTask.starts_on)
async def task_starts_on(message: Message, state: FSMContext) -> None:
    try:
        starts_on = parse_date(message.text or "")
    except ValueError as exc:
        await message.answer(str(exc))
        return

    data = await state.get_data()
    await state.update_data(starts_on=starts_on.isoformat())
    recurrence_type = RecurrenceType(data["recurrence_type"])

    if recurrence_type == RecurrenceType.WEEKLY:
        await state.set_state(NewTask.weekly_rule)
        await message.answer("У які дні тижня? Наприклад: пн,ср,пт або 1,3,5.")
        return
    if recurrence_type == RecurrenceType.CUSTOM:
        await state.set_state(NewTask.custom_rule)
        await message.answer("Введи cron-вираз, наприклад '0 9 * * 1-5'.")
        return

    await _confirm_task(message, state)


@router.message(NewTask.weekly_rule)
async def task_weekly_rule(message: Message, state: FSMContext) -> None:
    try:
        parse_weekdays(message.text or "")
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await state.update_data(recurrence_rule=(message.text or "").strip())
    await _confirm_task(message, state)


@router.message(NewTask.custom_rule)
async def task_custom_rule(message: Message, state: FSMContext) -> None:
    rule = (message.text or "").strip()
    if len(rule.split()) != 5:
        await message.answer("Поки підтримую 5-польовий cron: minute hour day month weekday.")
        return
    await state.update_data(recurrence_rule=rule)
    await _confirm_task(message, state)


@router.message(NewTask.confirm)
async def task_confirm(message: Message, session: AsyncSession, state: FSMContext) -> None:
    answer = (message.text or "").strip().lower()
    if answer not in {"так", "yes", "y", "+"}:
        await state.clear()
        await message.answer("Ок, скасував створення задачі.")
        return

    data = await state.get_data()
    creator = await upsert_user(session, message.from_user)
    workspace = await session.get(Workspace, data["workspace_id"])
    if workspace is None:
        await state.clear()
        await message.answer("Група більше не доступна. Спробуй /task ще раз.")
        return

    assignees = []
    for assignee_id in data["assignee_ids"]:
        assignee = await session.get(User, assignee_id)
        if assignee is not None:
            assignees.append(assignee)

    task = await create_task(
        session,
        workspace=workspace,
        creator=creator,
        assignees=assignees,
        title=data["title"],
        description=data["description"],
        recurrence_type=RecurrenceType(data["recurrence_type"]),
        recurrence_rule=data.get("recurrence_rule"),
        due_time=parse_time(data["due_time"]),
        starts_on=date.fromisoformat(data["starts_on"]),
    )
    await generate_occurrences_for_task(
        session,
        task=task,
        workspace=workspace,
        window_start=date.today(),
        window_end=date.today(),
    )
    await state.clear()
    await message.answer("Задачу створено. Вона з'явиться в групі у /today та нагадуваннях.")


async def _begin_task_flow(message: Message, state: FSMContext, workspace: Workspace) -> None:
    await state.clear()
    await state.update_data(workspace_id=workspace.id)
    await state.set_state(NewTask.title)
    await message.answer(f"Створюємо задачу для групи '{workspace.title}'. Напиши назву задачі.")


async def _is_active_chat_member(bot: Bot, chat_id: int, user_id: int) -> bool:
    member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
    return member.status not in {"left", "kicked"}


async def _confirm_task(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    text = (
        "<b>Підтверди задачу</b>\n"
        f"Назва: {data['title']}\n"
        f"Опис: {data.get('description') or '-'}\n"
        f"Розклад: {data['recurrence_type']}\n"
        f"Старт: {data['starts_on']}\n"
        f"Час: {data['due_time']}\n\n"
        "Напиши 'так' для створення або будь-що інше для скасування."
    )
    await state.set_state(NewTask.confirm)
    await message.answer(text, parse_mode="HTML")
