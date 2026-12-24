"""Is the person on track? Pure maths on numbers already fetched: no database, no HTTP.

"On track" means calories only: what was eaten over the last full days versus the daily target.
All of this is an estimate, not medical advice.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from statistics import mean

from app.models import Goal
from app.targets import KCAL_PER_KG_BODY_WEIGHT, BodyStats, maintenance_calories

MIN_DAYS = 3  # full days with food logged before we dare to judge
ON_TRACK_TOLERANCE = 0.05  # average within 5% of target: on track
CLOSE_TOLERANCE = 0.15  # within 15%: close; beyond that: off track
DAY_TOLERANCE = 0.10  # a single day within 10% of target counts as "near target"
MAINTAIN_BAND_KG = 0.5  # a goal weight this close to the starting weight means "maintain"

# What being over/under the target means for the person's direction of travel.
EFFECT = {
    ("lose", "over"): "That slows your weight loss.",
    ("lose", "under"): "You'll lose faster than planned, but eating this little is hard to keep up and can leave you tired.",
    ("gain", "over"): "You'll gain a little faster than planned.",
    ("gain", "under"): "That isn't enough to gain at your planned pace.",
    ("maintain", "over"): "Your weight will likely creep up.",
    ("maintain", "under"): "Your weight will likely drift down.",
}


@dataclass(frozen=True)
class Assessment:
    state: str  # "need_data" | "on_track" | "close" | "off_track"
    headline: str
    detail: str
    days_logged: int
    days_needed: int
    average_kcal: float | None
    on_target_days: int
    estimated_weekly_kg: float | None  # what this eating implies per week (negative = losing)
    planned_weekly_kg: float | None  # what the daily target was designed to give


def goal_direction(start_weight_kg: float | None, target_weight_kg: float | None) -> str | None:
    """'lose', 'gain', 'maintain', or None when we don't know the person's weights."""
    if start_weight_kg is None or target_weight_kg is None:
        return None
    gap = target_weight_kg - start_weight_kg
    if abs(gap) < MAINTAIN_BAND_KG:
        return "maintain"
    return "gain" if gap > 0 else "lose"


def maintenance_estimate(goal: Goal, current_weight_kg: float | None = None) -> float | None:
    """Calories needed to hold weight, from the stats saved with the goal (None if they typed targets by hand).

    A recent weigh-in beats the weight the goal was created with.
    """
    stats = (goal.weight_kg, goal.height_cm, goal.age, goal.sex, goal.activity)
    if any(value is None for value in stats):
        return None
    return maintenance_calories(BodyStats(
        weight_kg=current_weight_kg or goal.weight_kg,
        height_cm=goal.height_cm,
        age=goal.age,
        sex=goal.sex,
        activity=goal.activity,
        target_weight_kg=goal.target_weight_kg or goal.weight_kg,
        pace_kg_per_week=goal.pace_kg_per_week or 0,
    ))


def describe_weekly(kg: float) -> str:
    """-0.3 -> 'lose about 0.3 kg a week'; 0 -> 'stay about the same'."""
    if abs(kg) < 0.05:
        return "stay about the same"
    return f"{'lose' if kg < 0 else 'gain'} about {abs(kg):g} kg a week"


def _weekly_kg(daily_kcal: float, maintenance_kcal: float) -> float:
    return round((daily_kcal - maintenance_kcal) * 7 / KCAL_PER_KG_BODY_WEIGHT, 1) + 0.0  # + 0.0 turns -0.0 into 0.0


def fraction_from_target(kcal: float, target_kcal: float) -> float:
    """How far from the target, as a fraction (0.05 = 5% over).

    Rounded so 2100 vs 2000 is exactly 0.05, not 0.05000000000000004 (which would fall just outside a 5% limit).
    """
    return round(kcal / target_kcal - 1, 6)


def assess(
    target_kcal: float,
    daily: Sequence[tuple[date, float]],
    direction: str | None = None,
    maintenance_kcal: float | None = None,
) -> Assessment:
    """`daily` is (day, calories) for recent FULL days (today is unfinished, so it would look too low)."""
    logged = [kcal for _, kcal in daily if kcal > 0]
    base = dict(days_logged=len(logged), days_needed=MIN_DAYS, average_kcal=None, on_target_days=0,
                estimated_weekly_kg=None, planned_weekly_kg=None)
    if len(logged) < MIN_DAYS:
        return Assessment(
            state="need_data",
            headline="Not enough days yet",
            detail=f"Log food on at least {MIN_DAYS} full days and I'll tell you how you're doing. "
                   f"So far: {len(logged)} of the last {len(daily)}.",
            **base,
        )

    average = mean(logged)
    gap = fraction_from_target(average, target_kcal)
    side = "over" if gap > 0 else "under"
    near = sum(1 for kcal in logged if abs(fraction_from_target(kcal, target_kcal)) <= DAY_TOLERANCE)
    average_text = f"{round(average):,}"
    facts = dict(base, average_kcal=average, on_target_days=near)
    if maintenance_kcal is not None:
        facts.update(estimated_weekly_kg=_weekly_kg(average, maintenance_kcal),
                     planned_weekly_kg=_weekly_kg(target_kcal, maintenance_kcal))

    if abs(gap) <= ON_TRACK_TOLERANCE:
        return Assessment(
            state="on_track",
            headline="You're on track",
            detail=f"You averaged {average_text} kcal a day against a target of {round(target_kcal):,}.",
            **facts,
        )

    state = "close" if abs(gap) <= CLOSE_TOLERANCE else "off_track"
    amount = round(abs(average - target_kcal))
    effect = EFFECT.get((direction, side), "")
    return Assessment(
        state=state,
        headline=f"{'A bit' if state == 'close' else 'Well'} {side} your target",
        detail=(f"You averaged {average_text} kcal a day, {amount:,} {'above' if side == 'over' else 'below'} "
                f"your target of {round(target_kcal):,}. {effect}").strip(),
        **facts,
    )
