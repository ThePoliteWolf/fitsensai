"""Daily macro targets from body stats. Pure maths: no LLM, no I/O.

Uses the Mifflin-St Jeor equation, the standard estimate of resting energy use.
These are estimates, not medical advice.
"""

from dataclasses import dataclass

ACTIVITY_FACTORS = {
    "sedentary": 1.2,  # desk job, little exercise
    "light": 1.375,  # light exercise 1-3 days/week
    "moderate": 1.55,  # moderate exercise 3-5 days/week
    "active": 1.725,  # hard exercise 6-7 days/week
}
KCAL_PER_KG_BODY_WEIGHT = 7700
MAX_ADJUSTMENT = 0.25  # never move more than 25% away from maintenance
MIN_CALORIES = {"male": 1500, "female": 1200}
PROTEIN_G_PER_KG = 1.6
FAT_SHARE_OF_CALORIES = 0.25
CM_PER_INCH = 2.54
INCHES_PER_FOOT = 12


@dataclass(frozen=True)
class BodyStats:
    weight_kg: float
    height_cm: float
    age: int
    sex: str  # "male" | "female"
    activity: str  # key of ACTIVITY_FACTORS
    target_weight_kg: float
    pace_kg_per_week: float  # always positive; direction comes from target vs current


@dataclass(frozen=True)
class Targets:
    calories: int
    protein_g: int
    carbs_g: int
    fat_g: int


def feet_inches_to_cm(feet: float, inches: float = 0) -> float:
    return (feet * INCHES_PER_FOOT + inches) * CM_PER_INCH


def maintenance_calories(stats: BodyStats) -> float:
    sex_offset = 5 if stats.sex == "male" else -161
    bmr = 10 * stats.weight_kg + 6.25 * stats.height_cm - 5 * stats.age + sex_offset
    return bmr * ACTIVITY_FACTORS[stats.activity]


def calculate_targets(stats: BodyStats) -> Targets:
    maintenance = maintenance_calories(stats)
    daily_change = stats.pace_kg_per_week * KCAL_PER_KG_BODY_WEIGHT / 7
    daily_change = min(daily_change, maintenance * MAX_ADJUSTMENT)

    if stats.target_weight_kg < stats.weight_kg:
        calories = max(maintenance - daily_change, MIN_CALORIES[stats.sex])
        protein_basis_kg = stats.target_weight_kg  # don't scale protein to excess fat
    elif stats.target_weight_kg > stats.weight_kg:
        calories = maintenance + daily_change
        protein_basis_kg = stats.weight_kg
    else:
        calories = maintenance
        protein_basis_kg = stats.weight_kg

    protein_g = protein_basis_kg * PROTEIN_G_PER_KG
    fat_g = calories * FAT_SHARE_OF_CALORIES / 9
    carbs_g = max((calories - protein_g * 4 - fat_g * 9) / 4, 0)
    return Targets(
        calories=round(calories),
        protein_g=round(protein_g),
        carbs_g=round(carbs_g),
        fat_g=round(fat_g),
    )
