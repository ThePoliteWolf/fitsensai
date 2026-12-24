"""Weigh-ins. Database operations plus input checking. No HTTP in here."""

import math
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import WeightEntry

MIN_KG = 25  # same limits as the goals form
MAX_KG = 400


def parse_weight(text: str) -> float:
    """'72.46' or '72,5' -> 72.5 (one decimal). Raises ValueError with a message safe to show."""
    problem = ValueError(f"Enter your weight in kg, between {MIN_KG} and {MAX_KG}.")
    try:
        kg = float(text.strip().replace(",", "."))
    except ValueError:
        raise problem from None
    if not math.isfinite(kg) or not MIN_KG <= kg <= MAX_KG:
        raise problem
    return round(kg, 1)


def save_weight(session: Session, owner: str, day: date, kg: float) -> WeightEntry:
    entry = session.scalar(select(WeightEntry).where(WeightEntry.owner == owner, WeightEntry.day == day))
    if entry is None:
        entry = WeightEntry(owner=owner, day=day)
        session.add(entry)
    entry.weight_kg = kg
    session.commit()
    return entry


def delete_weight(session: Session, owner: str, entry_id: int) -> None:
    entry = session.get(WeightEntry, entry_id)
    if entry is not None and entry.owner == owner:
        session.delete(entry)
        session.commit()


def weights_since(session: Session, owner: str, start: date) -> list[WeightEntry]:
    """Oldest first, which is the order charts want."""
    stmt = select(WeightEntry).where(WeightEntry.owner == owner, WeightEntry.day >= start).order_by(WeightEntry.day)
    return list(session.scalars(stmt))


def recent_weights(session: Session, owner: str, limit: int) -> list[WeightEntry]:
    """Newest first, for the list people can delete from."""
    stmt = select(WeightEntry).where(WeightEntry.owner == owner).order_by(WeightEntry.day.desc()).limit(limit)
    return list(session.scalars(stmt))


def latest_weight(session: Session, owner: str) -> WeightEntry | None:
    return next(iter(recent_weights(session, owner, 1)), None)


def change_over(entries: list[WeightEntry], days: int) -> float | None:
    """Latest weight minus the oldest weigh-in within `days` of it. None if there aren't two to compare."""
    if len(entries) < 2:
        return None
    latest = entries[-1]
    window = [e for e in entries if e.day >= latest.day - timedelta(days=days)]
    if len(window) < 2:
        return None
    return round(latest.weight_kg - window[0].weight_kg, 1)
