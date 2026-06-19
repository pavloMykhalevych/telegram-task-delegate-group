from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from taskbot.domain.enums import RecurrenceType

WEEKDAY_ALIASES = {
    "mon": 0,
    "monday": 0,
    "пн": 0,
    "tue": 1,
    "tuesday": 1,
    "вт": 1,
    "wed": 2,
    "wednesday": 2,
    "ср": 2,
    "thu": 3,
    "thursday": 3,
    "чт": 3,
    "fri": 4,
    "friday": 4,
    "пт": 4,
    "sat": 5,
    "saturday": 5,
    "сб": 5,
    "sun": 6,
    "sunday": 6,
    "нд": 6,
}


@dataclass(frozen=True)
class ScheduleSpec:
    recurrence_type: RecurrenceType
    starts_on: date
    due_time: time
    timezone: str
    recurrence_rule: str | None = None
    ends_on: date | None = None


def parse_time(value: str) -> time:
    try:
        hour, minute = value.strip().split(":", maxsplit=1)
        return time(int(hour), int(minute))
    except ValueError as exc:
        raise ValueError("Час має бути у форматі HH:MM, наприклад 09:30") from exc


def parse_date(value: str, *, today: date | None = None) -> date:
    normalized = value.strip().lower()
    if normalized in {"today", "сьогодні"}:
        return today or date.today()
    if normalized in {"tomorrow", "завтра"}:
        return (today or date.today()) + timedelta(days=1)
    try:
        return date.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError("Дата має бути у форматі YYYY-MM-DD або 'сьогодні'/'завтра'") from exc


def parse_weekdays(rule: str | None) -> set[int]:
    if not rule:
        raise ValueError("Для щотижневого розкладу потрібні дні тижня")
    weekdays: set[int] = set()
    for raw_part in rule.split(","):
        part = raw_part.strip().lower()
        if not part:
            continue
        if part.isdigit():
            value = int(part)
            if not 1 <= value <= 7:
                raise ValueError("Дні тижня цифрами мають бути від 1 до 7")
            weekdays.add(value - 1)
        elif part in WEEKDAY_ALIASES:
            weekdays.add(WEEKDAY_ALIASES[part])
        else:
            raise ValueError(f"Невідомий день тижня: {raw_part}")
    if not weekdays:
        raise ValueError("Потрібен хоча б один день тижня")
    return weekdays


def occurrence_datetimes_between(spec: ScheduleSpec, start: date, end: date) -> list[datetime]:
    if end < start:
        return []

    tz = ZoneInfo(spec.timezone)
    effective_start = max(start, spec.starts_on)
    effective_end = min(end, spec.ends_on) if spec.ends_on else end
    if effective_end < effective_start:
        return []

    if spec.recurrence_type == RecurrenceType.CUSTOM:
        return _custom_cron_datetimes(spec, effective_start, effective_end, tz)

    result: list[datetime] = []
    current = effective_start
    weekly_days = parse_weekdays(spec.recurrence_rule) if spec.recurrence_type == RecurrenceType.WEEKLY else None

    while current <= effective_end:
        include = False
        if spec.recurrence_type == RecurrenceType.ONCE:
            include = current == spec.starts_on
        elif spec.recurrence_type == RecurrenceType.DAILY:
            include = True
        elif spec.recurrence_type == RecurrenceType.WEEKLY:
            include = current.weekday() in (weekly_days or set())

        if include:
            result.append(datetime.combine(current, spec.due_time, tzinfo=tz))
        current += timedelta(days=1)

    return result


def _custom_cron_datetimes(
    spec: ScheduleSpec, effective_start: date, effective_end: date, tz: ZoneInfo
) -> list[datetime]:
    if not spec.recurrence_rule:
        raise ValueError("Для custom schedule потрібен cron-вираз")

    from croniter import croniter

    start_dt = datetime.combine(effective_start, time.min, tzinfo=tz) - timedelta(seconds=1)
    end_dt = datetime.combine(effective_end, time.max, tzinfo=tz)
    iterator = croniter(spec.recurrence_rule, start_dt)

    result: list[datetime] = []
    while True:
        candidate = iterator.get_next(datetime)
        if candidate > end_dt:
            break
        if candidate.date() >= spec.starts_on:
            result.append(candidate)
    return result
