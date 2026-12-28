"""UTC day helpers. A day is the string YYYY-MM-DD; timestamps are integer milliseconds."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

DAY_MS = 86_400_000


def day_of(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def add_days(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def month_of(ms: int) -> str:
    return day_of(ms)[:7]


def is_day(s) -> bool:
    try:
        return isinstance(s, str) and len(s) == 10 and date.fromisoformat(s).isoformat() == s
    except ValueError:
        return False


def day_start_s(day: str) -> float:
    return datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()
