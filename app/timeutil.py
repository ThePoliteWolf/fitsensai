from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def as_utc(moment: datetime) -> datetime:
    """A stored time with its timezone. SQLite hands back naive datetimes, which are UTC."""
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment


def to_local(moment: datetime, timezone: str) -> datetime:
    """A stored time in the person's own timezone."""
    return as_utc(moment).astimezone(ZoneInfo(timezone))
