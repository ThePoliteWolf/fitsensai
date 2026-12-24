from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def to_local(moment: datetime, timezone: str) -> datetime:
    """A stored time in the person's own timezone. SQLite hands back naive datetimes, which are UTC."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(ZoneInfo(timezone))
