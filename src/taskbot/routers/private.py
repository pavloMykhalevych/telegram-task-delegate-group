from __future__ import annotations

from datetime import date, timedelta

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.domain.enums import RecurrenceType
from taskbot.telegram.keyboards import (
    assignee_picker_keyboard,
    confirm_task_keyboard,
    schedule_type_keyboard,
    start_date_keyboard,
    workspace_picker_keyboard,
)
from taskbot.domain.models import User, Workspace
from taskbot.domain.schedules import parse_date, parse_time, parse_weekdays
from taskbot.core.time_utils import local_today
from taskbot.repositories.tasks import create_task, generate_occurrences_for_task, get_users_by_ids
from taskbot.repositories.users import upsert_user
from taskbot.repositories.workspaces import (
    ensure_membership,
    get_workspace_by_chat_id,
    get_workspace_by_id,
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
    custom_start_date = State()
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
    await message.answer(
        "Для якої групи створити задачу?",
        reply_markup=workspace_picker_keyboard(
            [(workspace.id, workspace.title) for workspace in workspaces]
        ),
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
async def task_description(message: Message, session: AsyncSession, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    await state.update_data(description=None if raw == "-" else raw)
    await _ask_assignees(message, session, state)


@router.callback_query(NewTask.assignees, F.data.startswith("assignee:"))
async def toggle_assignee(callback: CallbackQuery, session: AsyncSession, state: FSMContext) -> None:
    user_id = callback.data.removeprefix("assignee:")
    data = await state.get_data()
    selected = set(data.get("assignee_ids", []))
    if user_id in selected:
        selected.remove(user_id)
    else:
        selected.add(user_id)

    await state.update_data(assignee_ids=list(selected))
    await callback.answer("Оновлено")
    await _edit_assignee_picker(callback, session, state)


@router.callback_query(NewTask.assignees, F.data == "assignees:done")
async def done_assignees(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if not data.get("assignee_ids"):
        await callback.answer("Вибери хоча б одного учасника", show_alert=True)
        return

    await state.set_state(NewTask.schedule_type)
    await callback.answer()
    await callback.message.answer("Який розклад?", reply_markup=schedule_type_keyboard())


@router.message(NewTask.assignees)
async def task_assignees_text_fallback(message: Message) -> None:
    await message.answer("Будь ласка, вибери учасників кнопками нижче.")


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
    await message.answer("З якої дати почати?", reply_markup=start_date_keyboard())


@router.callback_query(NewTask.starts_on, F.data.startswith("newtask:start:"))
async def task_start_date_button(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    choice = callback.data.split(":")[-1]
    if choice == "custom":
        await state.set_state(NewTask.custom_start_date)
        await callback.answer()
        await callback.message.answer("Введи дату старту у форматі YYYY-MM-DD.")
        return

    workspace = await _get_state_workspace(session, state)
    if workspace is None:
        await callback.answer("Група недоступна", show_alert=True)
        return

    today = local_today(workspace.timezone)
    starts_on = today if choice == "today" else today + timedelta(days=1)
    await state.update_data(starts_on=starts_on.isoformat())
    await callback.answer()
    await _after_start_date(callback.message, state)


@router.message(NewTask.starts_on)
async def task_starts_on(message: Message, session: AsyncSession, state: FSMContext) -> None:
    workspace = await _get_state_workspace(session, state)
    if workspace is None:
        await state.clear()
        await message.answer("Група більше не доступна. Спробуй /task ще раз.")
        return
    try:
        starts_on = parse_date(message.text or "", today=local_today(workspace.timezone))
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.update_data(starts_on=starts_on.isoformat())
    await _after_start_date(message, state)


@router.message(NewTask.custom_start_date)
async def task_custom_start_date(message: Message, session: AsyncSession, state: FSMContext) -> None:
    workspace = await _get_state_workspace(session, state)
    if workspace is None:
        await state.clear()
        await message.answer("Група більше не доступна. Спробуй /task ще раз.")
        return
    try:
        starts_on = parse_date(message.text or "", today=local_today(workspace.timezone))
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.update_data(starts_on=starts_on.isoformat())
    await _after_start_date(message, state)


async def _after_start_date(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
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


@router.callback_query(NewTask.confirm, F.data.startswith("newtask:confirm:"))
async def task_confirm_callback(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    answer = callback.data.split(":")[-1]
    if answer != "yes":
        await state.clear()
        await callback.answer("Скасовано")
        await callback.message.answer("Ок, скасував створення задачі.")
        return

    data = await state.get_data()
    creator = await upsert_user(session, callback.from_user)
    workspace = await get_workspace_by_id(session, data["workspace_id"])
    if workspace is None:
        await state.clear()
        await callback.answer("Група недоступна", show_alert=True)
        await callback.message.answer("Група більше не доступна. Спробуй /task ще раз.")
        return

    assignees = await get_users_by_ids(session, data["assignee_ids"])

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
        window_start=local_today(workspace.timezone),
        window_end=local_today(workspace.timezone),
    )
    await state.clear()
    await callback.answer("Задачу створено")
    await callback.message.answer("Задачу створено. Вона з'явиться в групі у /today та нагадуваннях.")


@router.message(NewTask.confirm)
async def task_confirm_text_fallback(message: Message) -> None:
    await message.answer("Будь ласка, підтверди створення кнопками нижче.")


async def _begin_task_flow(message: Message, state: FSMContext, workspace: Workspace) -> None:
    await state.clear()
    await state.update_data(workspace_id=workspace.id)
    await state.set_state(NewTask.title)
    await message.answer(f"Створюємо задачу для групи '{workspace.title}'. Напиши назву задачі.")


async def _is_active_chat_member(bot: Bot, chat_id: int, user_id: int) -> bool:
    member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
    return member.status not in {"left", "kicked"}


async def _get_state_workspace(session: AsyncSession, state: FSMContext) -> Workspace | None:
    data = await state.get_data()
    return await get_workspace_by_id(session, data["workspace_id"])


async def _confirm_task(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    text = (
        "<b>Підтверди задачу</b>\n"
        f"Назва: {data['title']}\n"
        f"Опис: {data.get('description') or '-'}\n"
        f"Розклад: {data['recurrence_type']}\n"
        f"Старт: {data['starts_on']}\n"
        f"Час: {data['due_time']}\n\n"
        "Створити задачу?"
    )
    await state.set_state(NewTask.confirm)
    await message.answer(text, parse_mode="HTML", reply_markup=confirm_task_keyboard())


async def _ask_assignees(message: Message, session: AsyncSession, state: FSMContext) -> None:
    data = await state.get_data()
    members = await _workspace_member_options(session, data["workspace_id"])
    if not members:
        await message.answer(
            "Я ще не бачу учасників цієї групи. Нехай вони напишуть мені /start або /task."
        )
        return

    await state.update_data(assignee_ids=[])
    await state.set_state(NewTask.assignees)
    await message.answer(
        "Кого назначити? Можна вибрати одного або кількох учасників.",
        reply_markup=assignee_picker_keyboard(members, set()),
    )


async def _edit_assignee_picker(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    members = await _workspace_member_options(session, data["workspace_id"])
    selected = set(data.get("assignee_ids", []))
    await callback.message.edit_reply_markup(reply_markup=assignee_picker_keyboard(members, selected))


async def _workspace_member_options(
    session: AsyncSession,
    workspace_id: str,
) -> list[tuple[str, str]]:
    memberships = await list_workspace_members(session, workspace_id)
    return [(membership.user.id, _user_button_label(membership.user)) for membership in memberships]


def _user_button_label(user: User) -> str:
    if user.username:
        return f"@{user.username}"
    return " ".join(part for part in [user.first_name, user.last_name] if part) or str(user.telegram_id)
