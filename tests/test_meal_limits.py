"""Absurd values, oversized text and future days never reach the database, from the form or from the AI."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.forms import ITEM_FIELDS
from app.main import create_app
from app.parser import MAX_ITEMS_PER_MEAL, MEAL_TEXT_LIMIT, ParseError, parse_meal
from tests.conftest import sign_in
from tests.helpers import EGG_JSON, HTMX, item_form

EGG_ITEM = EGG_JSON.removeprefix('{"items": [').removesuffix("]}")


def meal_form(count: int, **overrides) -> dict:
    """`count` copies of the same review-sheet row, saved as one meal."""
    row = item_form(**overrides)
    return {key: [value] * count if key in (*ITEM_FIELDS, "remember") else value for key, value in row.items()}


def refused(response) -> bool:
    return "Can&#39;t save" in response.text and "hx-trigger" not in response.headers


def test_huge_values_are_refused_so_the_home_page_keeps_working(logged_in):
    # Two of these used to add up to infinity, and the page that lists the meal then crashed.
    assert refused(logged_in.post("/meals", data=meal_form(2, calories="1e308"), headers=HTMX))
    page = logged_in.get("/?day=2026-01-05")
    assert page.status_code == 200
    assert "2 eggs" not in page.text


@pytest.mark.parametrize(("field", "value"), [
    ("calories", "10001"), ("grams", "10001"), ("protein_g", "1001"), ("carbs_g", "2001"), ("fat_g", "1001"),
    ("quantity", "10001"), ("quantity", "0.001"),
    ("name", "x" * 121), ("unit", "x" * 41), ("assumptions", "x" * 501),
])
def test_values_outside_the_limits_are_not_saved(logged_in, field, value):
    assert refused(logged_in.post("/meals", data=item_form(**{field: value}), headers=HTMX))
    assert "2 eggs" not in logged_in.get("/?day=2026-01-05").text


def test_the_largest_allowed_values_still_save(logged_in):
    biggest = item_form(quantity="10000", grams="10000", calories="10000", protein_g="1000", carbs_g="2000",
                        fat_g="1000", name="x" * 120, unit="x" * 40, assumptions="x" * 500)
    assert logged_in.post("/meals", data=biggest, headers=HTMX).status_code == 204


def test_a_meal_can_have_up_to_the_item_limit(logged_in):
    too_many = logged_in.post("/meals", data=meal_form(MAX_ITEMS_PER_MEAL + 1), headers=HTMX)
    assert refused(too_many)
    assert f"up to {MAX_ITEMS_PER_MEAL} foods" in too_many.text
    assert logged_in.post("/meals", data=meal_form(MAX_ITEMS_PER_MEAL), headers=HTMX).status_code == 204


def test_an_oversized_description_is_not_saved(logged_in):
    long_text = "x" * (MEAL_TEXT_LIMIT + 1)
    assert refused(logged_in.post("/meals", data=item_form(raw_text=long_text), headers=HTMX))
    assert long_text not in logged_in.get("/?day=2026-01-05").text


def test_meals_cannot_be_saved_for_a_future_day(logged_in, settings):
    tomorrow = (settings.today() + timedelta(days=1)).isoformat()
    response = logged_in.post("/meals", data=item_form(day=tomorrow), headers=HTMX)
    assert refused(response)
    assert "future day" in response.text


def test_parse_refuses_a_future_day_before_asking_the_ai(settings):
    questions = []
    app = create_app(settings, ask_llm=lambda system, text: questions.append(text) or EGG_JSON)
    with TestClient(app, follow_redirects=False) as client:
        sign_in(client)
        tomorrow = (settings.today() + timedelta(days=1)).isoformat()
        response = client.post("/parse", data={"text": "2 eggs", "day": tomorrow}, headers=HTMX)
    assert "future day" in response.text
    assert questions == []


@pytest.mark.parametrize("reply", [
    EGG_JSON.replace('"calories": 155', '"calories": 1e308'),
    EGG_JSON.replace('"quantity": 2', '"quantity": 0'),
    EGG_JSON.replace('"Boiled egg"', '"' + "x" * 121 + '"'),
    '{"items": [' + ",".join([EGG_ITEM] * (MAX_ITEMS_PER_MEAL + 1)) + "]}",
])
def test_ai_replies_outside_the_limits_never_reach_the_review_sheet(reply):
    with pytest.raises(ParseError):
        parse_meal("2 eggs", lambda system, text: reply)
