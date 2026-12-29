"""Turns submitted HTML forms into validated objects. Raises ValueError on bad input."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator
from starlette.datastructures import FormData

from app.parser import MAX_ITEMS_PER_MEAL, ParsedItem
from app.targets import ACTIVITY_FACTORS, BodyStats, Targets, feet_inches_to_cm

ITEM_FIELDS = (
    "name", "quantity", "unit", "grams",
    "calories", "protein_g", "carbs_g", "fat_g", "assumptions",
)


def items_from_form(form: FormData) -> tuple[list[ParsedItem], set[int]]:
    """Reads the per-row inputs of the preview table.

    Returns the items plus the row numbers the user ticked "remember this" on.
    """
    columns = {field: form.getlist(field) for field in ITEM_FIELDS}
    flags = form.getlist("remember")
    count = len(columns["name"])
    if count == 0:
        raise ValueError("Nothing to save.")
    if count > MAX_ITEMS_PER_MEAL:
        raise ValueError(f"A meal can have up to {MAX_ITEMS_PER_MEAL} foods.")
    if len(flags) != count or any(len(values) != count for values in columns.values()):
        raise ValueError("The form was incomplete. Please try again.")
    items = [ParsedItem(**{f: columns[f][i] for f in ITEM_FIELDS}) for i in range(count)]
    remember = {i for i, flag in enumerate(flags) if flag == "1"}
    return items, remember


class StatsForm(BaseModel):
    weight_kg: float = Field(ge=25, le=400)
    height_cm: float = Field(ge=100, le=250)
    age: int = Field(ge=15, le=100)
    sex: Literal["male", "female"]
    activity: str
    target_weight_kg: float = Field(ge=25, le=400)
    pace_kg_per_week: float = Field(gt=0, le=1)

    @field_validator("activity")
    @classmethod
    def known_activity(cls, value: str) -> str:
        if value not in ACTIVITY_FACTORS:
            raise ValueError("Pick an activity level.")
        return value


def stats_from_form(form: FormData) -> BodyStats:
    """Height can arrive as cm, or as feet + inches (converted here)."""
    data = dict(form.items())
    focus = data.get("focus")
    if focus == "maintain" or (focus == "muscle" and not data.get("target_weight_kg")):
        data["target_weight_kg"] = data.get("weight_kg")
    if not data.get("height_cm") and data.get("height_ft"):
        data["height_cm"] = feet_inches_to_cm(float(data["height_ft"]), float(data.get("height_in") or 0))
    stats = BodyStats(**StatsForm(**data).model_dump())
    if focus == "lose" and stats.target_weight_kg >= stats.weight_kg:
        raise ValueError("For weight loss, enter a goal weight below your current weight.")
    if focus == "muscle" and stats.target_weight_kg < stats.weight_kg:
        raise ValueError("For this plan, leave goal weight blank or enter your current weight or higher.")
    return stats


class TargetsForm(BaseModel):
    calories: int = Field(ge=500, le=10000)
    protein_g: int = Field(ge=0, le=1000)
    carbs_g: int = Field(ge=0, le=2000)
    fat_g: int = Field(ge=0, le=1000)


def targets_from_form(form: FormData) -> Targets:
    return Targets(**TargetsForm(**dict(form.items())).model_dump())
