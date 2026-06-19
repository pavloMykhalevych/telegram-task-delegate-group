from taskbot.telegram.callback_data import (
    assignee_callback,
    occurrence_callback,
    parse_occurrence_callback,
    parse_postpone_callback,
    postpone_callback,
)


def test_occurrence_callback_round_trip() -> None:
    occurrence_id = "12345678-1234-1234-1234-123456789abc"

    parsed = parse_occurrence_callback(occurrence_callback(occurrence_id, "done"))

    assert parsed.occurrence_id == occurrence_id
    assert parsed.action == "done"


def test_postpone_callback_round_trip() -> None:
    occurrence_id = "12345678-1234-1234-1234-123456789abc"

    parsed = parse_postpone_callback(postpone_callback(occurrence_id, 60))

    assert parsed.occurrence_id == occurrence_id
    assert parsed.minutes == 60


def test_assignee_callback_fits_telegram_limit() -> None:
    user_id = "12345678-1234-1234-1234-123456789abc"

    value = assignee_callback(user_id)

    assert value == f"assignee:{user_id}"
    assert len(value.encode()) <= 64
