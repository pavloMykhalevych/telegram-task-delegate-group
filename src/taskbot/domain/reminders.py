from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from taskbot.domain.enums import OccurrenceStatus, TERMINAL_OCCURRENCE_STATUSES


@dataclass(frozen=True)
class ReminderDecision:
    should_send: bool
    reason: str | None = None


def reminder_decision(
    *,
    due_at: datetime,
    status: OccurrenceStatus,
    now: datetime,
    last_reminded_at: datetime | None,
) -> ReminderDecision:
    if status in TERMINAL_OCCURRENCE_STATUSES or status == OccurrenceStatus.POSTPONED:
        return ReminderDecision(False)

    first_reminder_at = due_at - timedelta(hours=1)
    if now < first_reminder_at:
        return ReminderDecision(False)

    if last_reminded_at is None:
        if now < due_at:
            return ReminderDecision(True, "за 1 годину")
        return ReminderDecision(True, "час виконання")

    if last_reminded_at < due_at <= now:
        return ReminderDecision(True, "час виконання")

    if now >= due_at and now - last_reminded_at >= timedelta(hours=1):
        return ReminderDecision(True, "прострочено")

    return ReminderDecision(False)
