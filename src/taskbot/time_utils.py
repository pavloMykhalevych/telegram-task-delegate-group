from datetime import date, datetime
from zoneinfo import ZoneInfo


def local_now(timezone: str) -> datetime:
    return datetime.now(ZoneInfo(timezone))


def local_today(timezone: str) -> date:
    return local_now(timezone).date()
