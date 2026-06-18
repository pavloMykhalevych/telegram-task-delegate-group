from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from taskbot.enums import OccurrenceStatus, RecurrenceType
from taskbot.models import Task, TaskOccurrence, User, Workspace
from taskbot.schedules import ScheduleSpec, occurrence_datetimes_between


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
    today = today or date.today()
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


async def list_today_occurrences(
    session: AsyncSession,
    *,
    workspace: Workspace,
    today: date | None = None,
) -> list[TaskOccurrence]:
    today = today or date.today()
    stmt = _occurrence_query().where(
        TaskOccurrence.workspace_id == workspace.id,
        TaskOccurrence.scheduled_for == today,
        TaskOccurrence.status == OccurrenceStatus.PENDING,
    )
    result = await session.execute(stmt.order_by(TaskOccurrence.due_at))
    return list(result.scalars().unique().all())


async def get_occurrence(session: AsyncSession, occurrence_id: str) -> TaskOccurrence | None:
    result = await session.execute(
        _occurrence_query().where(TaskOccurrence.id == occurrence_id)
    )
    return result.scalars().unique().one_or_none()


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


async def postpone_occurrence(
    session: AsyncSession,
    *,
    occurrence: TaskOccurrence,
    actor: User,
    minutes: int,
    now: datetime | None = None,
) -> None:
    now = now or datetime.now(UTC)
    occurrence.due_at = now + timedelta(minutes=minutes)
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
