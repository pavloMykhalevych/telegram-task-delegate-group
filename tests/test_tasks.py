from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest

from taskbot.domain.enums import RecurrenceType
from taskbot.repositories.tasks import is_stale_daily_occurrence, postpone_occurrence


class FakeSession:
    def __init__(self) -> None:
        self.flushed = False

    async def flush(self) -> None:
        self.flushed = True


@pytest.mark.asyncio
async def test_postpone_uses_current_due_time_when_due_is_in_future() -> None:
    session = FakeSession()
    now = datetime(2026, 6, 18, 10, 0, tzinfo=UTC)
    occurrence = SimpleNamespace(
        due_at=now + timedelta(hours=1),
        scheduled_for=now.date(),
        status=None,
        status_changed_by_id=None,
        status_changed_at=None,
        last_reminded_at=None,
    )
    actor = SimpleNamespace(id="actor-id")

    await postpone_occurrence(
        session,
        occurrence=occurrence,
        actor=actor,
        minutes=60,
        timezone="Europe/Zagreb",
        now=now,
    )

    assert occurrence.due_at == now.astimezone(occurrence.due_at.tzinfo) + timedelta(hours=2)
    assert occurrence.scheduled_for == occurrence.due_at.date()
    assert session.flushed is True


def test_yesterday_daily_occurrence_is_stale() -> None:
    occurrence = SimpleNamespace(
        scheduled_for=date(2026, 6, 17),
        task=SimpleNamespace(recurrence_type=RecurrenceType.DAILY),
    )

    assert is_stale_daily_occurrence(occurrence, today=date(2026, 6, 18)) is True


def test_today_daily_occurrence_is_not_stale() -> None:
    occurrence = SimpleNamespace(
        scheduled_for=date(2026, 6, 18),
        task=SimpleNamespace(recurrence_type=RecurrenceType.DAILY),
    )

    assert is_stale_daily_occurrence(occurrence, today=date(2026, 6, 18)) is False


def test_yesterday_weekly_occurrence_is_not_daily_stale() -> None:
    occurrence = SimpleNamespace(
        scheduled_for=date(2026, 6, 17),
        task=SimpleNamespace(recurrence_type=RecurrenceType.WEEKLY),
    )

    assert is_stale_daily_occurrence(occurrence, today=date(2026, 6, 18)) is False
