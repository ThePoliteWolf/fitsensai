"""Database operations. No HTTP in here, so it's all easy to test."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Goal, Meal, MealItem, SavedFood, User
from app.parser import ParsedItem, gram_weight
from app.targets import BodyStats, Targets


@dataclass(frozen=True)
class Totals:
    calories: float = 0
    protein_g: float = 0
    carbs_g: float = 0
    fat_g: float = 0


def normalize_name(name: str) -> str:
    return " ".join(name.lower().split())


# --- saved foods ("remember this for next time") ---------------------------

def list_saved_foods(session: Session, owner: str) -> list[SavedFood]:
    return list(session.scalars(select(SavedFood).where(SavedFood.owner == owner)))


def recent_saved_foods(session: Session, owner: str, limit: int) -> list[SavedFood]:
    """The user's most recently saved foods, for the tap-to-add chips."""
    stmt = select(SavedFood).where(SavedFood.owner == owner).order_by(SavedFood.id.desc()).limit(limit)
    return list(session.scalars(stmt))


def apply_saved_foods(items: Iterable[ParsedItem], saved: Iterable[SavedFood]) -> list[ParsedItem]:
    """Replace the LLM's numbers with the user's own where we have a match."""
    lookup = {(food.name_key, food.unit.lower()): (food, 1) for food in saved}
    # Older saved foods can store nutrition per "100 grams" instead of per gram.
    for food, _ in list(lookup.values()):
        weight = gram_weight(1, food.unit, food.grams_per_unit)
        if weight:
            lookup.setdefault((food.name_key, "g"), (food, weight))
    result = []
    for item in items:
        match = lookup.get((normalize_name(item.name), item.unit.lower()))
        if match is None:
            result.append(item)
            continue
        food, portion_size = match
        q = item.quantity / portion_size
        result.append(item.model_copy(update={
            "name": food.name,
            "grams": food.grams_per_unit * q,
            "calories": food.calories_per_unit * q,
            "protein_g": food.protein_g_per_unit * q,
            "carbs_g": food.carbs_g_per_unit * q,
            "fat_g": food.fat_g_per_unit * q,
            "assumptions": "Using your saved numbers.",
        }))
    return result


def remember_food(session: Session, owner: str, item: ParsedItem) -> None:
    key, unit = normalize_name(item.name), item.unit.lower()
    food = session.scalar(select(SavedFood).where(
        SavedFood.owner == owner, SavedFood.name_key == key, SavedFood.unit == unit))
    if food is None:
        food = SavedFood(owner=owner, name_key=key, unit=unit)
        session.add(food)
    q = item.quantity
    food.name = item.name
    food.grams_per_unit = item.grams / q
    food.calories_per_unit = item.calories / q
    food.protein_g_per_unit = item.protein_g / q
    food.carbs_g_per_unit = item.carbs_g / q
    food.fat_g_per_unit = item.fat_g / q


# --- meals -----------------------------------------------------------------

def save_meal(
    session: Session,
    owner: str,
    eaten_on: date,
    raw_text: str,
    items: list[ParsedItem],
    remember: set[int] = frozenset(),
    slot: str | None = None,
) -> Meal:
    meal = Meal(owner=owner, eaten_on=eaten_on, raw_text=raw_text, slot=slot)
    meal.items = [MealItem(**item.model_dump()) for item in items]
    session.add(meal)
    for index in remember:
        if 0 <= index < len(items):
            remember_food(session, owner, items[index])
    session.commit()
    return meal


def meals_for_day(session: Session, owner: str, day: date) -> list[Meal]:
    stmt = select(Meal).where(Meal.owner == owner, Meal.eaten_on == day).order_by(Meal.created_at)
    return list(session.scalars(stmt))


def delete_meal(session: Session, owner: str, meal_id: int) -> None:
    meal = session.get(Meal, meal_id)
    if meal is not None and meal.owner == owner:
        session.delete(meal)
        session.commit()


def totals_for(meals: Iterable[Meal]) -> Totals:
    items = [item for meal in meals for item in meal.items]
    return Totals(
        calories=sum(i.calories for i in items),
        protein_g=sum(i.protein_g for i in items),
        carbs_g=sum(i.carbs_g for i in items),
        fat_g=sum(i.fat_g for i in items),
    )


def totals_by_day(session: Session, owner: str, end: date, days: int = 7) -> list[tuple[date, Totals]]:
    """Totals for each of the last `days` days ending at `end`, oldest first (days with nothing logged are all zeros)."""
    start = end - timedelta(days=days - 1)
    stmt = (
        select(
            Meal.eaten_on,
            func.sum(MealItem.calories), func.sum(MealItem.protein_g),
            func.sum(MealItem.carbs_g), func.sum(MealItem.fat_g),
        )
        .join(MealItem, MealItem.meal_id == Meal.id)
        .where(Meal.owner == owner, Meal.eaten_on >= start, Meal.eaten_on <= end)
        .group_by(Meal.eaten_on)
    )
    found = {day: Totals(*sums) for day, *sums in session.execute(stmt)}
    return [(start + timedelta(days=i), found.get(start + timedelta(days=i), Totals())) for i in range(days)]


def calories_by_day(session: Session, owner: str, end: date, days: int = 7) -> list[tuple[date, float]]:
    """Calories for each of the last `days` days ending at `end`, oldest first (zeros included)."""
    return [(day, totals.calories) for day, totals in totals_by_day(session, owner, end, days)]


def calories_by_slot(session: Session, owner: str, start: date, end: date) -> dict[str | None, float]:
    """Calories per meal label between two days (inclusive). The key None holds meals that have no label."""
    stmt = (
        select(Meal.slot, func.sum(MealItem.calories))
        .join(MealItem, MealItem.meal_id == Meal.id)
        .where(Meal.owner == owner, Meal.eaten_on >= start, Meal.eaten_on <= end)
        .group_by(Meal.slot)
    )
    return {slot: total for slot, total in session.execute(stmt)}


# --- goals -----------------------------------------------------------------

def get_goal(session: Session, owner: str) -> Goal | None:
    return session.scalar(select(Goal).where(Goal.owner == owner))


def daily_goal(session: Session, user: User) -> Goal | None:
    """Guest examples never enter the database or supply body stats for workout estimates."""
    goal = get_goal(session, user.owner)
    if goal is None and user.is_guest:
        return Goal(owner=user.owner, calories=2000, protein_g=120, carbs_g=245, fat_g=60, is_sample=True)
    return goal


def save_goal(session: Session, owner: str, targets: Targets, stats: BodyStats | None = None) -> Goal:
    goal = get_goal(session, owner) or Goal(owner=owner)
    goal.calories, goal.protein_g = targets.calories, targets.protein_g
    goal.carbs_g, goal.fat_g = targets.carbs_g, targets.fat_g
    if stats is not None:
        goal.weight_kg, goal.height_cm, goal.age = stats.weight_kg, stats.height_cm, stats.age
        goal.sex, goal.activity = stats.sex, stats.activity
        goal.target_weight_kg, goal.pace_kg_per_week = stats.target_weight_kg, stats.pace_kg_per_week
    session.add(goal)
    session.commit()
    return goal
