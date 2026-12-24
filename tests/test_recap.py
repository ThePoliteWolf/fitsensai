"""The weekly recap: the maths, the wording, and the page."""

import re
from datetime import date, timedelta

import pytest

from app.models import Goal, WeightEntry
from app.recap import MESSAGES, build_recap, slot_shares
from app.services import Totals
from tests.helpers import HTMX, OFF_LIMITS, item_form

START = date(2026, 1, 5)  # a Monday; the week runs START .. START + 6
GOAL = Goal(owner="1", calories=2000, protein_g=120, carbs_g=220, fat_g=60)


def week(*days):
    """Seven days, each (calories, protein) or None for a day with nothing logged."""
    return [(START + timedelta(days=i), Totals(*day) if day else Totals()) for i, day in enumerate(days)]


NEAR = (2000, 100)
FAR = (3000, 100)  # 50% over: nowhere near the target


def recap_of(days, weigh_ins=(), slot_kcal=None, goal=GOAL):
    return build_recap(goal, days, list(weigh_ins), slot_kcal or {})


# --- not enough data ---

def test_fewer_than_three_logged_days_is_not_enough_to_sum_up():
    recap = recap_of(week(NEAR, NEAR, None, None, None, None, None))
    assert recap.state == "need_data" and recap.days_logged == 2 and recap.average_kcal is None
    assert "at least 3" in recap.message and "2 of the last 7" in recap.message


def test_three_logged_days_is_enough():
    assert recap_of(week(NEAR, NEAR, NEAR, None, None, None, None)).state != "need_data"


# --- the numbers ---

def test_the_average_and_near_target_days_count_only_days_with_food():
    recap = recap_of(week((2000, 100), (2200, 100), (1800, 100), (3000, 100), None, None, None))
    assert recap.days_logged == 4
    assert recap.average_kcal == pytest.approx(2250)  # (2000 + 2200 + 1800 + 3000) / 4, not / 7
    assert recap.near_target_days == 3  # 3000 is 50% over


def test_near_target_is_within_ten_percent_either_way():
    assert recap_of(week((2200, 0), (1800, 0), NEAR, None, None, None, None)).near_target_days == 3  # exactly on the edge
    assert recap_of(week((2201, 0), (1799, 0), NEAR, None, None, None, None)).near_target_days == 1  # just outside


def test_protein_is_averaged_over_logged_days_and_counts_days_that_reached_the_goal():
    recap = recap_of(week((2000, 130), (2000, 120), (2000, 80), None, None, None, None))
    assert recap.average_protein_g == pytest.approx(110)
    assert recap.protein_days == 2  # 130 and 120 (exactly the goal counts)


def test_a_zero_protein_goal_does_not_count_every_day_as_a_hit():
    recap = recap_of(week(NEAR, NEAR, NEAR, None, None, None, None), goal=Goal(owner="1", calories=2000, protein_g=0, carbs_g=0, fat_g=0))
    assert recap.protein_target_g == 0 and recap.protein_days == 0


def test_the_recap_judges_against_the_base_goal_not_a_lighter_carry_over_one():
    # a day of 1,700 is 15% under the base 2,000: not near. (A carry-over target of 1,700 would make it exact.)
    assert recap_of(week((1700, 0), (1700, 0), (1700, 0), None, None, None, None)).near_target_days == 0


# --- the verdict ---

@pytest.mark.parametrize("near_days, expected", [(7, "great"), (5, "great"), (4, "okay"), (3, "okay"), (2, "rough"), (0, "rough")])
def test_the_tone_follows_how_many_logged_days_were_near_target(near_days, expected):
    days = week(*([NEAR] * near_days + [FAR] * (7 - near_days)))
    assert recap_of(days).state == expected


def test_a_week_shows_the_same_line_every_time_you_open_it():
    days = week(*[NEAR] * 7)
    assert recap_of(days).message == recap_of(days).message


def test_every_line_is_filled_in_and_never_mentions_weight_bodies_or_skipping_meals():
    for state, (headline, lines) in MESSAGES.items():
        for text in (headline, *lines):
            filled = text.format(near=5, logged=7)
            assert "{" not in filled and not re.search(OFF_LIMITS, filled, re.IGNORECASE), (state, text)


# --- best day ---

def test_the_best_day_is_the_near_target_day_with_the_most_protein():
    recap = recap_of(week((2000, 90), (2100, 140), (3000, 200), (1950, 110), None, None, None))
    assert (recap.best_day.day, recap.best_day.protein_g) == (START + timedelta(days=1), 140)  # 3,000 kcal isn't near target


def test_a_tie_goes_to_the_later_day():
    assert recap_of(week((2000, 100), (2000, 100), (2000, 100), None, None, None, None)).best_day.day == START + timedelta(days=2)


def test_there_is_no_best_day_when_no_day_was_near_target():
    assert recap_of(week(FAR, FAR, FAR, None, None, None, None)).best_day is None


# --- weight ---

def weigh(day_offset, kg):
    return WeightEntry(owner="1", day=START + timedelta(days=day_offset), weight_kg=kg)


def test_weight_change_needs_two_weigh_ins_and_is_last_minus_first():
    days = week(*[NEAR] * 7)
    assert recap_of(days, [weigh(0, 80.4), weigh(5, 80.0)]).weight_change_kg == -0.4
    assert recap_of(days, [weigh(0, 80.0)]).weight_change_kg is None
    assert recap_of(days, []).weight_change_kg is None


# --- where the calories go ---

def test_slot_shares_are_in_the_order_of_the_day_and_add_up_to_about_a_hundred():
    shares = slot_shares({"breakfast": 500, "lunch": 700, "dinner": 600, "snack": 200})
    assert [s.key for s in shares] == ["breakfast", "lunch", "dinner", "snack"]
    assert [s.percent for s in shares] == [25, 35, 30, 10]


def test_slot_shares_ignore_meals_with_no_label_and_are_empty_when_nothing_is_labelled():
    assert slot_shares({None: 5000}) == ()
    assert [s.percent for s in slot_shares({"lunch": 300, None: 9000})] == [0, 100, 0, 0]


def test_the_biggest_meal_and_the_unlabelled_note():
    recap = recap_of(week(*[NEAR] * 7), slot_kcal={"lunch": 400, "dinner": 900, None: 100})
    assert recap.biggest_slot.key == "dinner" and recap.biggest_slot.percent == 69
    assert recap.has_unlabelled is True
    assert recap_of(week(*[NEAR] * 7), slot_kcal={"dinner": 900}).has_unlabelled is False


# --- the page ---

def today(client):
    return client.app.state.settings.today()


def set_goal(client, calories="2000", protein="120"):
    data = {"calories": calories, "protein_g": protein, "carbs_g": "220", "fat_g": "60"}
    assert client.post("/goals/save", data=data, headers=HTMX).status_code == 204


def eat(client, days_ago, kcal, protein=100, slot=""):
    day = (today(client) - timedelta(days=days_ago)).isoformat()
    client.post("/meals", data=item_form(day=day, calories=str(kcal), protein_g=str(protein), slot=slot), headers=HTMX)


def test_you_must_be_signed_in(client):
    response = client.get("/recap")
    assert response.status_code == 303 and response.headers["location"].startswith("/login")


def test_without_a_goal_it_asks_you_to_set_one(logged_in):
    page = logged_in.get("/recap").text
    assert "Set your goals first" in page and "/goals" in page


def test_with_too_few_days_it_says_so_instead_of_showing_numbers(logged_in):
    set_goal(logged_in)
    eat(logged_in, 1, 2000)
    page = logged_in.get("/recap").text
    assert "Not enough days yet" in page and "Daily average" not in page


def test_the_page_shows_the_week_in_numbers_and_where_the_calories_go(logged_in):
    set_goal(logged_in)
    for days_ago in (1, 2, 3, 4):
        eat(logged_in, days_ago, 2000, protein=130, slot="dinner")
    page = logged_in.get("/recap").text
    assert "Daily average" in page and "2,000" in page
    assert "4 of 4" in page  # near target, and protein goal reached, on all four logged days
    assert "Where your calories go" in page and "Dinner is your biggest meal, with 100%" in page


def test_without_meal_labels_it_explains_how_to_get_the_breakdown(logged_in):
    set_goal(logged_in)
    for days_ago in (1, 2, 3):
        eat(logged_in, days_ago, 2000)
    assert "Pick breakfast, lunch, dinner or snack" in logged_in.get("/recap").text


def test_today_is_left_out_because_it_isnt_finished(logged_in):
    set_goal(logged_in)
    for days_ago in (1, 2, 3):
        eat(logged_in, days_ago, 2000)
    eat(logged_in, 0, 9000)  # a huge meal today must not drag the average up
    page = logged_in.get("/recap").text
    assert "3 of 7 days logged" in page and "9,000" not in page


def test_days_older_than_a_week_are_left_out(logged_in):
    set_goal(logged_in)
    for days_ago in (1, 2, 3):
        eat(logged_in, days_ago, 2000)
    eat(logged_in, 8, 5000)
    assert "3 of 7 days logged" in logged_in.get("/recap").text


def test_it_only_ever_uses_your_own_meals(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    for person in (priya, rahul):
        set_goal(person)
    for days_ago in (1, 2, 3):
        eat(priya, days_ago, 2000)
    assert "Not enough days yet" in rahul.get("/recap").text
    assert "3 of 7 days logged" in priya.get("/recap").text


def test_the_progress_page_links_to_the_recap(logged_in):
    assert 'href="/recap"' in logged_in.get("/progress").text
