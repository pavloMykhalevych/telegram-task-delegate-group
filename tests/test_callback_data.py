from taskbot.callback_data import (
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
