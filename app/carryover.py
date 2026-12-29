"""Yesterday's overage makes today's calorie target a little lighter ("carry-over").

Pure maths plus one tiny preference switch. Guard rails, because a punishing rule makes a bad habit:
  * it never chains: it looks at the BASE target, so one big day can't snowball into a starving one;
  * it is capped at a fraction of the base target;
  * it never pushes the target below the safe minimum for the person (when we know their sex);
  * no food logged yesterday means no adjustment (forgetting to log isn't an overage).
Only calories move. Protein is never cut to pay anything back.
"""

from collections.abc import Sequence
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app import services
from app.models import Goal, Preference
from app.targets import MIN_CALORIES

MAX_CARRYOVER_SHARE = 0.15  # at most 15% of the base target (300 kcal on 2,000)
MIN_CARRYOVER_KCAL = 50  # smaller than the noise in any calorie estimate: not worth mentioning


def safe_floor(goal: Goal | None) -> int | None:
    """The lowest calories we'll ever suggest for this person, or None when we don't know their sex."""
    return MIN_CALORIES.get(goal.sex) if goal is not None and goal.sex else None


def carryover_kcal(base_kcal: float, yesterday_kcal: float, floor_kcal: float | None = None) -> int:
    """How many kcal to take off today's target. 0 when nothing should change."""
    if yesterday_kcal <= 0:
        return 0
    allowed = base_kcal * MAX_CARRYOVER_SHARE
    if floor_kcal is not None:
        allowed = min(allowed, base_kcal - floor_kcal)
    carry = min(yesterday_kcal - base_kcal, allowed)
    return round(carry) if carry >= MIN_CARRYOVER_KCAL else 0


def carryovers_for_days(base_kcal: float, kcal_by_day: Sequence[float], floor_kcal: float | None = None) -> list[int]:
    """Carry-over for each day AFTER the first one, from the day before it (so N days in gives N-1 out)."""
    return [carryover_kcal(base_kcal, previous, floor_kcal) for previous in kcal_by_day[:-1]]


def carryover_for_day(session: Session, owner: str, goal: Goal | None, day: date) -> int:
    """kcal taken off `day`'s target because of what was eaten the day before (0 if off, or no goal)."""
    if goal is None or goal.is_sample or not carryover_enabled(session, owner):
        return 0
    ((_, yesterday),) = services.calories_by_day(session, owner, end=day - timedelta(days=1), days=1)
    return carryover_kcal(goal.calories, yesterday, safe_floor(goal))


# --- the on/off switch (a Preference row; no row means the default: on) ----------------------------

def carryover_enabled(session: Session, owner: str) -> bool:
    preference = session.get(Preference, owner)
    return preference.carryover if preference is not None else True


def set_carryover(session: Session, owner: str, on: bool) -> None:
    preference = session.get(Preference, owner) or Preference(owner=owner)
    preference.carryover = on
    session.add(preference)
    session.commit()
