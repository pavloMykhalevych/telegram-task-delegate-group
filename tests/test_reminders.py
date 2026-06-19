from datetime import UTC, datetime, timedelta

from taskbot.domain.enums import OccurrenceStatus
from taskbot.domain.reminders import reminder_decision


def test_sends_first_reminder_one_hour_before_due() -> None:
    due_at = datetime(2026, 6, 18, 10, tzinfo=UTC)

    decision = reminder_decision(
        due_at=due_at,
        status=OccurrenceStatus.PENDING,
        now=due_at - timedelta(hours=1),
        last_reminded_at=None,
    )

    assert decision.should_send is True
    assert decision.reason == "за 1 годину"


def test_sends_due_time_reminder_after_first_reminder() -> None:
    due_at = datetime(2026, 6, 18, 10, tzinfo=UTC)

    decision = reminder_decision(
        due_at=due_at,
        status=OccurrenceStatus.PENDING,
        now=due_at,
        last_reminded_at=due_at - timedelta(hours=1),
    )

    assert decision.should_send is True
    assert decision.reason == "час виконання"


def test_sends_hourly_overdue_reminder() -> None:
    due_at = datetime(2026, 6, 18, 10, tzinfo=UTC)

    decision = reminder_decision(
        due_at=due_at,
        status=OccurrenceStatus.PENDING,
        now=due_at + timedelta(hours=2),
        last_reminded_at=due_at + timedelta(hours=1),
    )

    assert decision.should_send is True
    assert decision.reason == "прострочено"


def test_stops_for_terminal_status() -> None:
    due_at = datetime(2026, 6, 18, 10, tzinfo=UTC)

    decision = reminder_decision(
        due_at=due_at,
        status=OccurrenceStatus.DONE,
        now=due_at + timedelta(hours=3),
        last_reminded_at=None,
    )

    assert decision.should_send is False
