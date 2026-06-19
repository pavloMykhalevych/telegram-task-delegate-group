from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from taskbot.domain.enums import OccurrenceStatus, RecurrenceType
from taskbot.domain.models import Task, TaskOccurrence, User, Workspace
from taskbot.domain.schedules import ScheduleSpec, occurrence_datetimes_between
from taskbot.core.time_utils import local_today


async def create_task(
    session: AsyncSession,
    *,
    workspace: Workspace,
    creator: User,
    assignees: list[User],
    title: str,
    description: str | None,
    recurrence_type: RecurrenceType,
    due_time: time,
    starts_on: date,
    recurrence_rule: str | None = None,
    ends_on: date | None = None,
) -> Task:
    task = Task(
        workspace_id=workspace.id,
        creator_id=creator.id,
        title=title,
        description=description,
        recurrence_type=recurrence_type,
        recurrence_rule=recurrence_rule,
        due_time=due_time,
        starts_on=starts_on,
        ends_on=ends_on,
        assignees=assignees,
    )
    session.add(task)
    await session.flush()
    return task


async def generate_occurrences_for_task(
    session: AsyncSession,
    *,
    task: Task,
    workspace: Workspace,
    window_start: date,
    window_end: date,
) -> list[TaskOccurrence]:
    spec = ScheduleSpec(
        recurrence_type=task.recurrence_type,
        recurrence_rule=task.recurrence_rule,
        starts_on=task.starts_on,
        ends_on=task.ends_on,
        due_time=task.due_time,
        timezone=workspace.timezone,
    )
    due_datetimes = occurrence_datetimes_between(spec, window_start, window_end)
    created: list[TaskOccurrence] = []

    for due_at in due_datetimes:
        result = await session.execute(
            select(TaskOccurrence).where(
                TaskOccurrence.task_id == task.id,
                TaskOccurrence.scheduled_for == due_at.date(),
            )
        )
        if result.scalar_one_or_none() is not None:
            continue
        occurrence = TaskOccurrence(
            task_id=task.id,
            workspace_id=workspace.id,
            scheduled_for=due_at.date(),
            due_at=due_at,
        )
        session.add(occurrence)
        created.append(occurrence)

    await session.flush()
    return created


async def generate_occurrences_for_workspace(
    session: AsyncSession,
    *,
    workspace: Workspace,
    window_days: int,
    today: date | None = None,
) -> int:
    today = today or local_today(workspace.timezone)
    result = await session.execute(
        select(Task)
        .options(selectinload(Task.assignees))
        .where(Task.workspace_id == workspace.id, Task.is_active.is_(True))
    )
    count = 0
    for task in result.scalars().all():
        created = await generate_occurrences_for_task(
            session,
            task=task,
            workspace=workspace,
            window_start=today,
            window_end=today + timedelta(days=window_days),
        )
        count += len(created)
    return count


async def expire_stale_daily_occurrences(
    session: AsyncSession,
    *,
    workspace: Workspace,
    today: date | None = None,
    now: datetime | None = None,
) -> list[TaskOccurrence]:
    today = today or local_today(workspace.timezone)
    now = now or datetime.now(UTC)
    stmt = (
        _occurrence_query()
        .join(Task, TaskOccurrence.task_id == Task.id)
        .where(
            TaskOccurrence.workspace_id == workspace.id,
            TaskOccurrence.scheduled_for < today,
            TaskOccurrence.status == OccurrenceStatus.PENDING,
            Task.recurrence_type == RecurrenceType.DAILY,
        )
    )
    result = await session.execute(stmt.order_by(TaskOccurrence.due_at))
    occurrences = list(result.scalars().unique().all())
    for occurrence in occurrences:
        occurrence.status = OccurrenceStatus.MISSED
        occurrence.status_changed_at = now
        occurrence.last_reminded_at = None
    await session.flush()
    return occurrences


async def list_today_occurrences(
    session: AsyncSession,
    *,
    workspace: Workspace,
    today: date | None = None,
) -> list[TaskOccurrence]:
    today = today or local_today(workspace.timezone)
    stmt = _occurrence_query().where(
        TaskOccurrence.workspace_id == workspace.id,
        TaskOccurrence.scheduled_for == today,
        TaskOccurrence.status == OccurrenceStatus.PENDING,
    )
    result = await session.execute(stmt.order_by(TaskOccurrence.due_at))
    return list(result.scalars().unique().all())


async def list_today_occurrences_for_summary(
    session: AsyncSession,
    *,
    workspace: Workspace,
    today: date | None = None,
) -> list[TaskOccurrence]:
    today = today or local_today(workspace.timezone)
    stmt = _occurrence_query().where(
        TaskOccurrence.workspace_id == workspace.id,
        TaskOccurrence.scheduled_for == today,
        TaskOccurrence.status.in_([OccurrenceStatus.PENDING, OccurrenceStatus.DONE]),
    )
    result = await session.execute(stmt.order_by(TaskOccurrence.due_at))
    return list(result.scalars().unique().all())


async def list_today_done_occurrences(
    session: AsyncSession,
    *,
    workspace: Workspace,
    today: date | None = None,
) -> list[TaskOccurrence]:
    today = today or local_today(workspace.timezone)
    stmt = _occurrence_query().where(
        TaskOccurrence.workspace_id == workspace.id,
        TaskOccurrence.scheduled_for == today,
        TaskOccurrence.status == OccurrenceStatus.DONE,
    )
    result = await session.execute(stmt.order_by(TaskOccurrence.status_changed_at, TaskOccurrence.due_at))
    return list(result.scalars().unique().all())


async def get_occurrence(session: AsyncSession, occurrence_id: str) -> TaskOccurrence | None:
    result = await session.execute(
        _occurrence_query().where(TaskOccurrence.id == occurrence_id)
    )
    return result.scalars().unique().one_or_none()


async def get_users_by_ids(session: AsyncSession, user_ids: list[str]) -> list[User]:
    if not user_ids:
        return []
    result = await session.execute(select(User).where(User.id.in_(user_ids)))
    users_by_id = {user.id: user for user in result.scalars().all()}
    return [users_by_id[user_id] for user_id in user_ids if user_id in users_by_id]


async def set_occurrence_status(
    session: AsyncSession,
    *,
    occurrence: TaskOccurrence,
    actor: User,
    status: OccurrenceStatus,
) -> None:
    occurrence.status = status
    occurrence.status_changed_by_id = actor.id
    occurrence.status_changed_at = datetime.now(UTC)
    if status == OccurrenceStatus.DONE:
        occurrence.completed_by_id = actor.id
    await session.flush()


async def reopen_occurrence(
    session: AsyncSession,
    *,
    occurrence: TaskOccurrence,
    actor: User,
) -> None:
    occurrence.status = OccurrenceStatus.PENDING
    occurrence.completed_by_id = None
    occurrence.status_changed_by_id = actor.id
    occurrence.status_changed_at = datetime.now(UTC)
    await session.flush()


async def postpone_occurrence(
    session: AsyncSession,
    *,
    occurrence: TaskOccurrence,
    actor: User,
    minutes: int,
    timezone: str,
    now: datetime | None = None,
) -> None:
    tz = ZoneInfo(timezone)
    now = (now or datetime.now(UTC)).astimezone(tz)
    due_at = occurrence.due_at
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=UTC)
    due_at = due_at.astimezone(tz)
    occurrence.due_at = max(now, due_at) + timedelta(minutes=minutes)
    occurrence.scheduled_for = occurrence.due_at.date()
    occurrence.status = OccurrenceStatus.PENDING
    occurrence.status_changed_by_id = actor.id
    occurrence.status_changed_at = now
    occurrence.last_reminded_at = None
    await session.flush()


async def list_due_reminders(session: AsyncSession, *, now: datetime) -> list[TaskOccurrence]:
    result = await session.execute(
        _occurrence_query().where(
            TaskOccurrence.status == OccurrenceStatus.PENDING,
            TaskOccurrence.due_at <= now + timedelta(hours=1),
        )
    )
    return list(result.scalars().unique().all())


def _occurrence_query() -> Select[tuple[TaskOccurrence]]:
    return select(TaskOccurrence).options(
        selectinload(TaskOccurrence.task).selectinload(Task.assignees)
    )


def task_assignee_ids(task: Task) -> set[str]:
    return {user.id for user in task.assignees}


def is_stale_daily_occurrence(occurrence: TaskOccurrence, *, today: date) -> bool:
    return (
        occurrence.task.recurrence_type == RecurrenceType.DAILY
        and occurrence.scheduled_for < today
    )
