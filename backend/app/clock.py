from datetime import UTC, date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


def today_local(now: datetime, tz: ZoneInfo) -> date:
    """Return calendar date in the configured application timezone."""
    return now.astimezone(tz).date()


def get_clock() -> Clock:
    return SystemClock()
