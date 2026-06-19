from datetime import date, time

from taskbot.domain.enums import RecurrenceType
from taskbot.domain.schedules import ScheduleSpec, occurrence_datetimes_between, parse_time, parse_weekdays


def test_parse_time_accepts_hh_mm() -> None:
    assert parse_time("09:30") == time(9, 30)


def test_daily_occurrences_between_dates() -> None:
    spec = ScheduleSpec(
        recurrence_type=RecurrenceType.DAILY,
        starts_on=date(2026, 6, 18),
        due_time=time(9, 0),
        timezone="Europe/Kyiv",
    )

    occurrences = occurrence_datetimes_between(spec, date(2026, 6, 18), date(2026, 6, 20))

    assert [item.date() for item in occurrences] == [
        date(2026, 6, 18),
        date(2026, 6, 19),
        date(2026, 6, 20),
    ]


def test_once_occurrence_only_on_start_date() -> None:
    spec = ScheduleSpec(
        recurrence_type=RecurrenceType.ONCE,
        starts_on=date(2026, 6, 19),
        due_time=time(12, 0),
        timezone="Europe/Kyiv",
    )

    occurrences = occurrence_datetimes_between(spec, date(2026, 6, 18), date(2026, 6, 20))

    assert len(occurrences) == 1
    assert occurrences[0].date() == date(2026, 6, 19)


def test_weekly_occurrences_support_ukrainian_aliases() -> None:
    spec = ScheduleSpec(
        recurrence_type=RecurrenceType.WEEKLY,
        recurrence_rule="пн,ср,пт",
        starts_on=date(2026, 6, 15),
        due_time=time(10, 0),
        timezone="Europe/Kyiv",
    )

    occurrences = occurrence_datetimes_between(spec, date(2026, 6, 15), date(2026, 6, 21))

    assert [item.weekday() for item in occurrences] == [0, 2, 4]


def test_parse_weekdays_accepts_iso_numbers() -> None:
    assert parse_weekdays("1,3,7") == {0, 2, 6}
