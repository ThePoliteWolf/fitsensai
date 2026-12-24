"""Meal labels: breakfast / lunch / dinner / snack."""

import html
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.config import Settings
from app.meal_slots import SLOTS, parse_slot, suggest_slot
from app.models import Meal
from tests.helpers import HTMX, item_form

# --- the pure rules ---

@pytest.mark.parametrize("hour, expected", [
    (5, "breakfast"), (8, "breakfast"), (10, "breakfast"),
    (11, "lunch"), (13, "lunch"), (15, "lunch"),
    (16, "snack"), (18, "snack"),
    (19, "dinner"), (21, "dinner"), (22, "dinner"),
    (23, "snack"), (0, "snack"), (3, "snack"), (4, "snack"),
])
def test_the_suggested_meal_follows_the_time_of_day(hour, expected):
    assert suggest_slot(hour) == expected


def test_every_hour_of_the_day_has_a_valid_suggestion():
    assert {suggest_slot(hour) for hour in range(24)} <= set(SLOTS)


def test_an_empty_label_means_no_label_and_a_made_up_one_is_refused():
    assert parse_slot("") is None
    assert parse_slot("lunch") == "lunch"
    with pytest.raises(ValueError):
        parse_slot("brunch")


# --- through the real app ---

def pretend_it_is(monkeypatch, hour: int):
    moment = datetime(2026, 1, 5, hour, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    monkeypatch.setattr(Settings, "now", lambda self: moment)
    return moment.date().isoformat()


def checked_slot(page: str) -> str | None:
    match = re.search(r'name="slot" value="(\w+)"[^>]*\schecked', page)
    return match.group(1) if match else None


def test_the_review_sheet_preselects_the_meal_for_the_time_of_day(logged_in, monkeypatch):
    today = pretend_it_is(monkeypatch, hour=8)
    page = logged_in.post("/parse", data={"text": "2 eggs", "day": today}, headers=HTMX).text
    assert checked_slot(page) == "breakfast"
    for key in SLOTS:  # and offers all four
        assert f'name="slot" value="{key}"' in page


def test_an_older_day_gets_no_guess_so_a_backfilled_meal_isnt_mislabelled(logged_in, monkeypatch):
    pretend_it_is(monkeypatch, hour=8)
    page = logged_in.post("/parse", data={"text": "2 eggs", "day": "2026-01-03"}, headers=HTMX).text
    assert checked_slot(page) is None


def saved_meals(client) -> list[Meal]:
    with client.app.state.session_factory() as session:
        return list(session.scalars(select(Meal)))


def test_the_chosen_meal_is_saved_and_shown_on_the_meal_card(logged_in):
    day = logged_in.app.state.settings.today().isoformat()
    assert logged_in.post("/meals", data=item_form(day=day, slot="lunch"), headers=HTMX).status_code == 204
    assert [meal.slot for meal in saved_meals(logged_in)] == ["lunch"]
    assert "Lunch" in logged_in.get("/").text


def test_a_made_up_meal_is_refused_and_nothing_is_saved(logged_in):
    message = html.unescape(logged_in.post("/meals", data=item_form(slot="brunch"), headers=HTMX).text)
    assert "Can't save" in message and "Pick breakfast" in message
    assert saved_meals(logged_in) == []


def test_a_form_without_a_meal_still_saves_as_unlabelled(logged_in):
    day = logged_in.app.state.settings.today().isoformat()
    assert logged_in.post("/meals", data=item_form(day=day), headers=HTMX).status_code == 204
    assert [meal.slot for meal in saved_meals(logged_in)] == [None]
    assert "Breakfast ·" not in logged_in.get("/").text
