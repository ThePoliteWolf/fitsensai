from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registers tables)
from app.db import Base
from app.parser import ParsedItem, ParseError, build_system_prompt, parse_meal
from app.services import (
    apply_saved_foods, calories_by_day, delete_meal, list_saved_foods,
    meals_for_day, save_meal, totals_for,
)

EGG_JSON = (
    '{"items": [{"name": "Boiled egg", "quantity": 2, "unit": "piece", "grams": 100,'
    ' "calories": 155, "protein_g": 13, "carbs_g": 1, "fat_g": 11, "assumptions": "Large eggs."}]}'
)


def egg(**overrides) -> ParsedItem:
    base = dict(name="Boiled egg", quantity=2, unit="piece", grams=100,
                calories=155, protein_g=13, carbs_g=1, fat_g=11)
    return ParsedItem(**{**base, **overrides})


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


# --- parser ---

def test_parse_meal_reads_llm_json():
    items = parse_meal("2 eggs", lambda system, text: EGG_JSON)
    assert items[0].name == "Boiled egg"
    assert items[0].calories == 155


def test_parse_meal_rejects_empty_text():
    with pytest.raises(ParseError):
        parse_meal("   ", lambda s, t: EGG_JSON)


def test_parse_meal_rejects_garbage_from_llm():
    with pytest.raises(ParseError):
        parse_meal("2 eggs", lambda s, t: "not json at all")


def test_parse_meal_rejects_negative_macros():
    bad = EGG_JSON.replace('"calories": 155', '"calories": -5')
    with pytest.raises(ParseError):
        parse_meal("2 eggs", lambda s, t: bad)


def test_known_foods_are_added_to_the_prompt():
    prompt = build_system_prompt([("Dal tadka", "katori")])
    assert "Dal tadka (katori)" in prompt
    assert "saved these foods" in prompt
    assert "saved these foods" not in build_system_prompt([])


# --- services ---

def test_save_meal_and_totals(session):
    save_meal(session, "me", date(2026, 1, 5), "2 eggs", [egg(), egg(name="Toast", calories=80)])
    meals = meals_for_day(session, "me", date(2026, 1, 5))
    assert len(meals) == 1
    assert totals_for(meals).calories == 235


def test_delete_meal_only_deletes_own_meals(session):
    meal = save_meal(session, "me", date(2026, 1, 5), "2 eggs", [egg()])
    delete_meal(session, "someone-else", meal.id)
    assert meals_for_day(session, "me", date(2026, 1, 5))
    delete_meal(session, "me", meal.id)
    assert not meals_for_day(session, "me", date(2026, 1, 5))


def test_remembered_food_overrides_llm_numbers_scaled_by_quantity(session):
    # User corrects 2 eggs to 140 kcal total => 70 per piece.
    save_meal(session, "me", date(2026, 1, 5), "2 eggs", [egg(calories=140)], remember={0})
    saved = list_saved_foods(session, "me")
    assert saved[0].calories_per_unit == 70

    llm_guess = egg(name="boiled  EGG", quantity=3, calories=300)
    result = apply_saved_foods([llm_guess], saved)[0]
    assert result.calories == 210
    assert result.name == "Boiled egg"


def test_remembering_twice_updates_instead_of_duplicating(session):
    save_meal(session, "me", date(2026, 1, 5), "a", [egg(calories=140)], remember={0})
    save_meal(session, "me", date(2026, 1, 6), "b", [egg(calories=160)], remember={0})
    saved = list_saved_foods(session, "me")
    assert len(saved) == 1
    assert saved[0].calories_per_unit == 80


def test_unmatched_foods_are_left_alone(session):
    save_meal(session, "me", date(2026, 1, 5), "a", [egg()], remember={0})
    other = egg(name="Paneer", unit="g")
    assert apply_saved_foods([other], list_saved_foods(session, "me")) == [other]


def test_calories_by_day_fills_gaps_with_zero(session):
    save_meal(session, "me", date(2026, 1, 5), "a", [egg()])
    days = calories_by_day(session, "me", end=date(2026, 1, 6), days=3)
    assert days == [(date(2026, 1, 4), 0), (date(2026, 1, 5), 155), (date(2026, 1, 6), 0)]
