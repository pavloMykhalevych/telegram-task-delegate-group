from __future__ import annotations

import html
from datetime import datetime

from taskbot.models import TaskOccurrence, User


def mention_user(user: User) -> str:
    label = html.escape(user.first_name or user.username or str(user.telegram_id))
    if user.username:
        return f"@{html.escape(user.username)}"
    return f'<a href="tg://user?id={user.telegram_id}">{label}</a>'


def render_occurrence(occurrence: TaskOccurrence) -> str:
    task = occurrence.task
    assignees = ", ".join(mention_user(user) for user in task.assignees) or "без assignee"
    due = _format_due(occurrence.due_at)
    description = f"\n{html.escape(task.description)}" if task.description else ""
    return (
        f"<b>{html.escape(task.title)}</b>\n"
        f"Кому: {assignees}\n"
        f"Коли: {due}\n"
        f"Статус: <code>{occurrence.status.value}</code>"
        f"{description}"
    )


def render_today_digest(occurrences: list[TaskOccurrence]) -> str:
    if not occurrences:
        return "На сьогодні активних задач немає."

    lines = ["<b>Задачі на сьогодні</b>"]
    for index, occurrence in enumerate(occurrences, start=1):
        assignees = ", ".join(mention_user(user) for user in occurrence.task.assignees)
        due = _format_due(occurrence.due_at)
        lines.append(f"{index}. <b>{html.escape(occurrence.task.title)}</b> - {due} - {assignees}")
    return "\n".join(lines)


def _format_due(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M")
