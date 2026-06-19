from datetime import UTC, datetime
from types import SimpleNamespace

from taskbot.domain.enums import OccurrenceStatus
from taskbot.telegram.messages import render_done_today, render_hourly_summary, render_occurrence


def test_hourly_summary_returns_none_when_everything_done() -> None:
    user = SimpleNamespace(id="u1", username="pavlo", first_name="Pavlo", last_name=None)
    occurrence = SimpleNamespace(
        status=OccurrenceStatus.DONE,
        task=SimpleNamespace(assignees=[user]),
    )

    assert render_hourly_summary([occurrence], "14:55") is None


def test_hourly_summary_counts_done_and_pending_per_user() -> None:
    user = SimpleNamespace(id="u1", username="pavlo", first_name="Pavlo", last_name=None)
    done = SimpleNamespace(status=OccurrenceStatus.DONE, task=SimpleNamespace(assignees=[user]))
    pending = SimpleNamespace(status=OccurrenceStatus.PENDING, task=SimpleNamespace(assignees=[user]))

    text = render_hourly_summary([done, pending], "14:55")

    assert text is not None
    assert "@pavlo" in text
    assert "Не готово" in text


def test_manual_summary_renders_when_everything_done() -> None:
    user = SimpleNamespace(id="u1", username="pavlo", first_name="Pavlo", last_name=None)
    occurrence = SimpleNamespace(
        status=OccurrenceStatus.DONE,
        task=SimpleNamespace(assignees=[user]),
    )

    text = render_hourly_summary([occurrence], "зараз", only_if_pending=False)

    assert text is not None
    assert "@pavlo" in text
    assert "Готово" in text


def test_done_today_lists_completed_task_and_actor() -> None:
    actor = SimpleNamespace(
        id="actor-id",
        username="ira",
        first_name="Ira",
        last_name=None,
        telegram_id=1,
    )
    assignee = SimpleNamespace(
        id="assignee-id",
        username="pavlo",
        first_name="Pavlo",
        last_name=None,
        telegram_id=2,
    )
    occurrence = SimpleNamespace(
        completed_by_id="actor-id",
        task=SimpleNamespace(title="Buy milk", assignees=[assignee]),
    )

    text = render_done_today([occurrence], {"actor-id": actor})

    assert "Buy milk" in text
    assert "@ira" in text
    assert "@pavlo" in text


def test_occurrence_time_is_rendered_in_workspace_timezone() -> None:
    assignee = SimpleNamespace(
        id="assignee-id",
        username="pavlo",
        first_name="Pavlo",
        last_name=None,
        telegram_id=2,
    )
    occurrence = SimpleNamespace(
        due_at=datetime(2026, 6, 19, 10, 0, tzinfo=UTC),
        status=OccurrenceStatus.PENDING,
        task=SimpleNamespace(title="Water plants", description=None, assignees=[assignee]),
    )

    text = render_occurrence(occurrence, timezone="Europe/Zagreb")

    assert "2026-06-19 12:00" in text
