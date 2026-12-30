from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import models, talk_back
from app.db import Base
from app.parser import ParsedItem, ParseError, build_system_prompt, parse_meal
from app.services import (
    apply_saved_foods, calories_by_day, delete_meal, list_saved_foods,
    meals_for_day, save_meal, totals_for,
)
from app.templating import macro_grams, portion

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


@pytest.mark.parametrize("quantity,unit,grams", [
    (1, "100 grams", 100), (2, "50g", 100), (100, "Grams", 100), (0.5, " 200 GM ", 100),
    (1, "100 g", 0), (100, "g", 100),
])
def test_gram_weight_is_shown_once_without_rescaling_nutrition(quantity, unit, grams):
    item = egg(name="Cooked rice", quantity=quantity, unit=unit, grams=grams, calories=130)
    assert (item.quantity, item.unit, item.grams, item.calories) == (100, "g", 100, 130)
    assert portion(quantity, unit, grams) == "100 g"
    assert talk_back.describe([item], None).startswith("I heard 100 g Cooked rice.")


def test_counted_and_conflicting_portions_remain_explicit():
    assert portion(1, "katori", 150) == "1 katori · 150 g"
    assert portion(2, "piece", 100) == "2 piece · 100 g"
    assert portion(1, "100 grams", 120) == "1 × 100 grams · 120 g"
    assert portion(1100, "g", 1100) == "1100 g"


@pytest.mark.parametrize("value, expected", [(0, "0"), (0.003, "<0.01"), (0.28, "0.28"), (3, "3"), (28.17, "28.2")])
def test_macro_display(value, expected):
    assert macro_grams(value) == expected


def test_rice_review_and_saved_meal(logged_in, settings):
    logged_in.app.state.ask_llm = lambda system, text: (
        '{"items":[{"name":"Cooked rice","quantity":1,"unit":"100 grams","grams":100,'
        '"calories":130,"protein_g":3,"carbs_g":28,"fat_g":0.28}]}'
    )
    data = {"day": settings.today().isoformat(), "text": "100 grams rice", "reply_language": "en-IN"}
    sheet = logged_in.post("/parse", data=data).text
    assert 'data-bind="amount">100 g</p>' in sheet
    assert 'name="unit" value="g"' in sheet
    assert 'data-bind="calories">130</span>' in sheet
    assert 'data-bind="fat_g">0.28</span>g' in sheet
    assert 'name="fat_g" value="0.28"' in sheet
    result = logged_in.post("/meals", data={
        "day": data["day"], "raw_text": data["text"], "name": "Cooked rice", "quantity": "1",
        "unit": "100 grams", "grams": "100", "calories": "130", "protein_g": "3", "carbs_g": "28",
        "fat_g": "0.28", "assumptions": "", "remember": "1",
    })
    assert result.status_code == 204
    home = logged_in.get("/").text
    assert 'data-text="100 g Cooked rice"' in home
    assert ">100 g</span>" in home
    assert "F 0.28g</span>" in home
    assert '0.28<span class="text-xs' in home
    assert "1 100 grams" not in home


def test_old_saved_gram_portions_keep_their_per_gram_values():
    saved = models.SavedFood(name="Rice", name_key="rice", unit="100 grams", grams_per_unit=100,
                             calories_per_unit=130, protein_g_per_unit=3, carbs_g_per_unit=28, fat_g_per_unit=0)
    item = egg(name="Rice", quantity=150, unit="g", grams=150)
    result = apply_saved_foods([item], [saved])[0]
    assert (result.grams, result.calories, result.carbs_g) == (150, 195, 42)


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
