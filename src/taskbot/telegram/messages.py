from __future__ import annotations

import html
from datetime import datetime
from zoneinfo import ZoneInfo

from taskbot.domain.models import TaskOccurrence, User


def mention_user(user: User) -> str:
    label = html.escape(user.first_name or user.username or str(user.telegram_id))
    if user.username:
        return f"@{html.escape(user.username)}"
    return f'<a href="tg://user?id={user.telegram_id}">{label}</a>'


def render_occurrence(occurrence: TaskOccurrence, *, timezone: str | None = None) -> str:
    task = occurrence.task
    assignees = ", ".join(mention_user(user) for user in task.assignees) or "без assignee"
    due = _format_due(occurrence.due_at, timezone=timezone)
    description = f"\n{html.escape(task.description)}" if task.description else ""
    return (
        f"<b>{html.escape(task.title)}</b>\n"
        f"Кому: {assignees}\n"
        f"Коли: {due}\n"
        f"Статус: <code>{occurrence.status.value}</code>"
        f"{description}"
    )


def render_today_digest(occurrences: list[TaskOccurrence], *, timezone: str | None = None) -> str:
    if not occurrences:
        return "На сьогодні активних задач немає."

    lines = ["<b>Задачі на сьогодні</b>"]
    for index, occurrence in enumerate(occurrences, start=1):
        assignees = ", ".join(mention_user(user) for user in occurrence.task.assignees)
        due = _format_due(occurrence.due_at, timezone=timezone)
        lines.append(f"{index}. <b>{html.escape(occurrence.task.title)}</b> - {due} - {assignees}")
    return "\n".join(lines)


def render_hourly_summary(
    occurrences: list[TaskOccurrence],
    hour_label: str,
    *,
    only_if_pending: bool = True,
) -> str | None:
    stats: dict[str, dict[str, int | str]] = {}
    pending_total = 0

    for occurrence in occurrences:
        for user in occurrence.task.assignees:
            label = _plain_user_label(user)
            user_stats = stats.setdefault(user.id, {"label": label, "done": 0, "pending": 0})
            status = _status_value(occurrence.status)
            if status == "done":
                user_stats["done"] = int(user_stats["done"]) + 1
            elif status == "pending":
                user_stats["pending"] = int(user_stats["pending"]) + 1
                pending_total += 1

    if only_if_pending and pending_total == 0:
        return None
    if not stats:
        return "На сьогодні задач немає."

    lines = [f"<b>Підсумок на {html.escape(hour_label)}</b>", "<pre>"]
    lines.append(f"{'Учасник':<20} {'Готово':>6} {'Не готово':>9}")
    for item in sorted(stats.values(), key=lambda row: str(row["label"]).lower()):
        if int(item["done"]) == 0 and int(item["pending"]) == 0:
            continue
        label = str(item["label"])[:20]
        lines.append(f"{label:<20} {int(item['done']):>6} {int(item['pending']):>9}")
    lines.append("</pre>")
    return "\n".join(lines)


def render_done_today(
    occurrences: list[TaskOccurrence],
    completed_by: dict[str, User],
) -> str:
    if not occurrences:
        return "Сьогодні ще немає виконаних задач."

    lines = ["<b>Виконано сьогодні</b>"]
    for index, occurrence in enumerate(occurrences, start=1):
        actor = completed_by.get(occurrence.completed_by_id or "")
        actor_label = mention_user(actor) if actor is not None else "невідомо хто"
        assignees = ", ".join(mention_user(user) for user in occurrence.task.assignees)
        lines.append(
            f"{index}. <b>{html.escape(occurrence.task.title)}</b> - "
            f"{actor_label} / assignee: {assignees}"
        )
    return "\n".join(lines)


def _format_due(value: datetime, *, timezone: str | None = None) -> str:
    if timezone is not None:
        value = value.astimezone(ZoneInfo(timezone))
    return value.strftime("%Y-%m-%d %H:%M")


def _plain_user_label(user: User) -> str:
    if user.username:
        return f"@{user.username}"
    return " ".join(part for part in [user.first_name, user.last_name] if part) or str(user.telegram_id)


def _status_value(status: object) -> str:
    return getattr(status, "value", str(status))
