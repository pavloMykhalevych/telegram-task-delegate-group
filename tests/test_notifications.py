from datetime import datetime
from zoneinfo import ZoneInfo

from taskbot.services.notifications import scheduled_summary_label


def test_scheduled_summary_allows_noon_slot() -> None:
    now = datetime(2026, 6, 19, 12, 0, tzinfo=ZoneInfo("Europe/Zagreb"))

    assert scheduled_summary_label(now) == "12:00"


def test_scheduled_summary_allows_evening_slot() -> None:
    now = datetime(2026, 6, 19, 22, 5, tzinfo=ZoneInfo("Europe/Zagreb"))

    assert scheduled_summary_label(now) == "22:00"


def test_scheduled_summary_rejects_old_hourly_slot() -> None:
    now = datetime(2026, 6, 19, 9, 55, tzinfo=ZoneInfo("Europe/Zagreb"))

    assert scheduled_summary_label(now) is None


def test_scheduled_summary_rejects_late_noon_slot() -> None:
    now = datetime(2026, 6, 19, 12, 6, tzinfo=ZoneInfo("Europe/Zagreb"))

    assert scheduled_summary_label(now) is None
