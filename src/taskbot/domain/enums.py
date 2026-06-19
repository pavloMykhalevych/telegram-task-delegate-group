from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"


class RecurrenceType(StrEnum):
    ONCE = "once"
    DAILY = "daily"
    WEEKLY = "weekly"
    CUSTOM = "custom"


class OccurrenceStatus(StrEnum):
    PENDING = "pending"
    DONE = "done"
    POSTPONED = "postponed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    MISSED = "missed"


TERMINAL_OCCURRENCE_STATUSES = {
    OccurrenceStatus.DONE,
    OccurrenceStatus.SKIPPED,
    OccurrenceStatus.CANCELLED,
    OccurrenceStatus.MISSED,
}
