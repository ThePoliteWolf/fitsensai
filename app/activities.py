"""The exercise log: a record of what was burned.

This is information only. Nothing here changes the calorie ring, the daily targets or the progress verdict,
and burned calories are never added to what someone may eat.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import services, weights
from app.models import Activity

MIN_MINUTES, MAX_MINUTES = 1, 600
MIN_KCAL, MAX_KCAL = 1, 5000


@dataclass(frozen=True)
class ActivityType:
    label: str
    met: float  # intensity: how many times the resting burn (the standard "Compendium of Physical Activities" idea)


# Typical, middle-of-the-road values. People who know their real number can type it in instead.
ACTIVITY_TYPES = {
    "walking": ActivityType("Walking", 3.5),
    "running": ActivityType("Running", 9.0),
    "cycling": ActivityType("Cycling", 7.0),
    "gym": ActivityType("Gym / strength training", 5.0),
    "hiit": ActivityType("HIIT / circuit training", 8.0),
    "yoga": ActivityType("Yoga", 3.0),
    "swimming": ActivityType("Swimming", 6.0),
    "dancing": ActivityType("Dancing / Zumba", 5.0),
    "sport": ActivityType("Sport (football, badminton...)", 6.0),
    "other": ActivityType("Other activity", 4.0),
}


@dataclass(frozen=True)
class NewActivity:
    kind: str
    minutes: int
    calories: int


@dataclass(frozen=True)
class DaySummary:
    items: list[Activity]
    burned: int
    weight_kg: float | None  # what the automatic estimate would use; None means the person must type calories


def estimate_calories(kind: str, minutes: int, weight_kg: float) -> int:
    """calories = MET x body weight (kg) x hours. A rough guide, not a measurement."""
    return round(ACTIVITY_TYPES[kind].met * weight_kg * minutes / 60)


def build_activity(kind: str, minutes_text: str, calories_text: str, weight_kg: float | None) -> NewActivity:
    """Checks what was typed. Raises ValueError with a message that is safe to show."""
    if kind not in ACTIVITY_TYPES:
        raise ValueError("Pick an activity.")
    try:
        minutes = int(minutes_text.strip())
    except ValueError:
        minutes = 0
    if not MIN_MINUTES <= minutes <= MAX_MINUTES:
        raise ValueError(f"Enter the minutes as a whole number, between {MIN_MINUTES} and {MAX_MINUTES}.")

    if calories_text.strip():
        try:
            calories = float(calories_text.strip().replace(",", "."))
        except ValueError:
            calories = math.nan
        if not math.isfinite(calories) or not MIN_KCAL <= calories <= MAX_KCAL:
            raise ValueError(f"Calories burned must be a number between {MIN_KCAL} and {MAX_KCAL}.")
        return NewActivity(kind, minutes, round(calories))

    if weight_kg is None:
        raise ValueError("Type the calories burned, or add your weight on the Progress page so I can estimate it.")
    return NewActivity(kind, minutes, estimate_calories(kind, minutes, weight_kg))


def body_weight(session: Session, owner: str) -> float | None:
    """Latest weigh-in, else the weight the goals were calculated from, else unknown."""
    latest = weights.latest_weight(session, owner)
    if latest is not None:
        return latest.weight_kg
    goal = services.get_goal(session, owner)
    return goal.weight_kg if goal is not None else None


def save_activity(session: Session, owner: str, day: date, new: NewActivity) -> Activity:
    activity = Activity(owner=owner, day=day, kind=new.kind, minutes=new.minutes, calories=new.calories)
    session.add(activity)
    session.commit()
    return activity


def delete_activity(session: Session, owner: str, activity_id: int) -> None:
    activity = session.get(Activity, activity_id)
    if activity is not None and activity.owner == owner:
        session.delete(activity)
        session.commit()


def total_burned(activities: Iterable[Activity]) -> int:
    return round(sum(activity.calories for activity in activities))


def day_summary(session: Session, owner: str, day: date) -> DaySummary:
    stmt = (select(Activity).options(selectinload(Activity.workout))
            .where(Activity.owner == owner, Activity.day == day).order_by(Activity.id))
    items = list(session.scalars(stmt))
    return DaySummary(items, total_burned(items), body_weight(session, owner))
