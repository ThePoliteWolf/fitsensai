"""Your data as spreadsheet files (CSV): a backup, or something to hand to a dietitian.

Every function takes the owner and reads only that person's rows. A new file type is one function plus one
line in EXPORTS, and the Account page picks it up by itself.
"""

import csv
import io
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.activities import ACTIVITY_TYPES
from app.exercises import GUIDES
from app.meal_slots import SLOTS
from app.models import Activity, Meal, WeightEntry
from app.timeutil import to_local

# A spreadsheet runs any text starting with one of these as a formula (=HYPERLINK(...) can leak data).
FORMULA_STARTERS = ("=", "+", "-", "@", "\t", "\r")
EXCEL_BOM = "\ufeff"  # without it Excel reads the file as Latin-1 and garbles Hindi and accented text


def _safe(value):
    """Plain text stays plain text: a leading ' stops a spreadsheet treating it as a formula. Numbers pass through."""
    if isinstance(value, str) and value.startswith(FORMULA_STARTERS):
        return "'" + value
    return value


def _csv(header: list[str], rows: Iterable[list]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows([_safe(value) for value in row] for row in rows)
    return EXCEL_BOM + buffer.getvalue()


def food_log_csv(session: Session, owner: str, timezone: str) -> str:
    """One row per food eaten, in the order it was eaten."""
    stmt = (
        select(Meal).where(Meal.owner == owner).options(selectinload(Meal.items))
        .order_by(Meal.eaten_on, Meal.created_at, Meal.id)
    )
    return _csv(
        ["Date", "Time", "Meal", "What you typed", "Food", "Quantity", "Unit", "Grams",
         "Calories", "Protein (g)", "Carbs (g)", "Fat (g)"],
        (
            [meal.eaten_on.isoformat(), to_local(meal.created_at, timezone).strftime("%H:%M"), SLOTS.get(meal.slot, ""),
             meal.raw_text, item.name, round(item.quantity, 2), item.unit, round(item.grams, 1),
             round(item.calories, 1), round(item.protein_g, 1), round(item.carbs_g, 1), round(item.fat_g, 1)]
            for meal in session.scalars(stmt) for item in meal.items
        ),
    )


def weight_csv(session: Session, owner: str, timezone: str) -> str:
    stmt = select(WeightEntry).where(WeightEntry.owner == owner).order_by(WeightEntry.day)
    return _csv(["Date", "Weight (kg)"], ([entry.day.isoformat(), entry.weight_kg] for entry in session.scalars(stmt)))


def activity_csv(session: Session, owner: str, timezone: str) -> str:
    stmt = select(Activity).where(Activity.owner == owner).order_by(Activity.day, Activity.created_at, Activity.id)
    return _csv(
        ["Date", "Activity", "Minutes", "Calories burned"],
        (
            [a.day.isoformat(), ACTIVITY_TYPES[a.kind].label if a.kind in ACTIVITY_TYPES else a.kind,
             a.minutes, round(a.calories) if a.calories else ""]
            for a in session.scalars(stmt)
        ),
    )


def workout_csv(session: Session, owner: str, timezone: str) -> str:
    stmt = (select(Activity).where(Activity.owner == owner, Activity.workout.has())
            .options(selectinload(Activity.workout)).order_by(Activity.day, Activity.id))
    def rows():
        for activity in session.scalars(stmt):
            workout = activity.workout
            session_fields = [activity.day.isoformat(), workout.name]
            for move in workout.moves:
                yield session_fields + [GUIDES[move["id"]].name, move["sets"], move["reps"], "", ""]
            if cardio := workout.cardio:
                for interval in cardio["intervals"]:
                    yield session_fields + [GUIDES[interval["id"]].name, "", "", interval["minutes"], cardio["effort"]]

    return _csv(["Date", "Workout", "Exercise", "Sets", "Reps per set", "Cardio minutes", "Effort"], rows())



@dataclass(frozen=True)
class Export:
    label: str
    blurb: str
    build: Callable[[Session, str, str], str]  # (session, owner, timezone) -> the CSV text


EXPORTS = {
    "workouts": Export("Workouts", "Completed exercises with sets and repetitions", workout_csv),
    "food": Export("Food log", "Everything you ate, one row per food, with its macros", food_log_csv),
    "weight": Export("Weigh-ins", "Your weight on each day you logged it", weight_csv),
    "activity": Export("Exercise", "Your activity sessions and the calories burned", activity_csv),
}
