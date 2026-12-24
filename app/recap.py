"""The weekly recap: the last 7 full days in a few friendly numbers. Pure maths on data already fetched.

"Near target" is the same rule the Progress verdict uses (progress.assess). Like it, the recap judges against the
BASE calorie goal, never the carry-over one. The wording is warm on purpose: it never scolds, never mentions
weight or bodies, and never suggests eating less (tests enforce that).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from app import progress, weights
from app.meal_slots import SLOTS
from app.models import Goal, WeightEntry
from app.services import Totals

RECAP_DAYS = 7
GREAT_SHARE, OKAY_SHARE = 0.7, 0.4  # of the logged days that were near target

# Placeholders: {near} days near target, {logged} days logged. Same week, same line (seeded by the week's last day).
MESSAGES = {
    "great": ("Strong week!", (
        "Ekdum mast hafta! {near} din target ke paas rahe. Yehi consistency chahiye.",
        "Shabaash! Is hafte {near} din plan pe rahe. Aise hi chalte raho.",
        "Topper week! {near} of {logged} din target ke aas-paas. Mummy ko bhi bata do.",
    )),
    "okay": ("Decent week", (
        "Theek-thaak hafta raha. {near} din plan pe, agle hafte ek aur din badha lo?",
        "Aadha kaam ho gaya, boss. {near} din target ke paas. Agle hafte aur behtar.",
        "Not bad! {near} of {logged} din on target. Thoda aur focus, aur full marks.",
    )),
    "rough": ("Tough week, no stress", (
        "Is hafte thoda mushkil raha, koi baat nahi. Naya hafta, naya plate.",
        "Har hafta perfect nahi hota. Bas logging jaari rakho, baaki ho jayega.",
        "Ek kharaab hafta kuch nahi bigaadta. Kal se phir se shuru, ekdum simple.",
    )),
}


@dataclass(frozen=True)
class SlotShare:
    key: str
    label: str
    kcal: float
    percent: int  # of the calories that have a meal label


@dataclass(frozen=True)
class BestDay:
    day: date
    calories: float
    protein_g: float


@dataclass(frozen=True)
class Recap:
    state: str  # "need_data" | "great" | "okay" | "rough"
    headline: str
    message: str
    start: date
    end: date
    days_logged: int
    average_kcal: float | None = None
    target_kcal: int = 0
    near_target_days: int = 0
    average_protein_g: float | None = None
    protein_target_g: int = 0
    protein_days: int = 0  # days that reached the protein target
    weight_change_kg: float | None = None
    best_day: BestDay | None = None
    slots: tuple[SlotShare, ...] = ()
    biggest_slot: SlotShare | None = None
    has_unlabelled: bool = False  # some calories were logged with no meal label (before labels existed)


def slot_shares(slot_kcal: dict[str | None, float]) -> tuple[SlotShare, ...]:
    """Where the labelled calories went, in the order of the day. Empty when nothing has a label yet."""
    labelled = sum(slot_kcal.get(key, 0) for key in SLOTS)
    if labelled <= 0:
        return ()
    return tuple(
        SlotShare(key, label, slot_kcal.get(key, 0), round(slot_kcal.get(key, 0) / labelled * 100))
        for key, label in SLOTS.items()
    )


def _best_day(logged: Sequence[tuple[date, Totals]], target_kcal: float) -> BestDay | None:
    """Of the days near the calorie target, the one with the most protein (the later day wins a tie)."""
    near = [
        (day, totals) for day, totals in logged
        if abs(progress.fraction_from_target(totals.calories, target_kcal)) <= progress.DAY_TOLERANCE
    ]
    if not near:
        return None
    day, totals = max(near, key=lambda pair: (pair[1].protein_g, pair[0]))
    return BestDay(day, totals.calories, totals.protein_g)


def build_recap(
    goal: Goal,
    days: Sequence[tuple[date, Totals]],
    weigh_ins: list[WeightEntry],
    slot_kcal: dict[str | None, float],
) -> Recap:
    """`days` is the week, oldest first, one entry per day (zeros for days with nothing logged)."""
    start, end = days[0][0], days[-1][0]
    logged = [(day, totals) for day, totals in days if totals.calories > 0]
    if len(logged) < progress.MIN_DAYS:
        return Recap(
            state="need_data", headline="Not enough days yet", start=start, end=end, days_logged=len(logged),
            message=f"Log food on at least {progress.MIN_DAYS} full days and I'll sum up your week. "
                    f"So far: {len(logged)} of the last {len(days)}.",
        )

    verdict = progress.assess(goal.calories, [(day, totals.calories) for day, totals in days])
    share = verdict.on_target_days / len(logged)
    state = "great" if share >= GREAT_SHARE else "okay" if share >= OKAY_SHARE else "rough"
    headline, lines = MESSAGES[state]
    message = lines[end.toordinal() % len(lines)].format(near=verdict.on_target_days, logged=len(logged))

    shares = slot_shares(slot_kcal)
    return Recap(
        state=state, headline=headline, message=message, start=start, end=end, days_logged=len(logged),
        average_kcal=verdict.average_kcal, target_kcal=goal.calories, near_target_days=verdict.on_target_days,
        average_protein_g=sum(totals.protein_g for _, totals in logged) / len(logged),
        protein_target_g=goal.protein_g,
        protein_days=sum(1 for _, totals in logged if goal.protein_g and totals.protein_g >= goal.protein_g),
        weight_change_kg=weights.change_over(weigh_ins, RECAP_DAYS),
        best_day=_best_day(logged, goal.calories),
        slots=shares,
        biggest_slot=max(shares, key=lambda slot: slot.kcal) if shares else None,
        has_unlabelled=slot_kcal.get(None, 0) > 0,
    )
