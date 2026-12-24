"""Carry-over: yesterday's overage lightens today's calorie target. Maths first, then through the real app."""

import re
from datetime import timedelta

import pytest

from app.carryover import (
    MAX_CARRYOVER_SHARE,
    MIN_CARRYOVER_KCAL,
    carryover_enabled,
    carryover_kcal,
    carryovers_for_days,
    safe_floor,
    set_carryover,
)
from app.charts import calorie_chart
from tests.helpers import HTMX, item_form, switch_state
from tests.test_charts import days

GOAL = {"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"}


# --- the maths ---

def test_going_over_takes_the_overage_off_the_next_target():
    assert carryover_kcal(2000, 2200) == 200


def test_the_carry_is_capped_so_one_huge_day_cannot_starve_the_next():
    cap = round(2000 * MAX_CARRYOVER_SHARE)
    assert carryover_kcal(2000, 4000) == cap == 300


def test_eating_at_or_under_the_target_changes_nothing():
    assert carryover_kcal(2000, 2000) == 0
    assert carryover_kcal(2000, 1500) == 0  # no bonus for undereating: that would encourage skipping food


def test_a_day_with_nothing_logged_changes_nothing():
    assert carryover_kcal(2000, 0) == 0


def test_a_tiny_overage_is_ignored_as_noise():
    assert carryover_kcal(2000, 2000 + MIN_CARRYOVER_KCAL - 1) == 0
    assert carryover_kcal(2000, 2000 + MIN_CARRYOVER_KCAL) == MIN_CARRYOVER_KCAL


def test_the_target_never_drops_below_the_safe_minimum():
    assert carryover_kcal(1300, 2500, floor_kcal=1200) == 100  # 15% would be 195, but 1,200 is the floor
    assert carryover_kcal(1200, 3000, floor_kcal=1200) == 0  # already at the floor: nothing to take


def test_safe_floor_comes_from_the_persons_sex_and_is_unknown_for_hand_typed_goals():
    class Goal:
        def __init__(self, sex):
            self.sex = sex

    assert safe_floor(Goal("female")) == 1200 and safe_floor(Goal("male")) == 1500
    assert safe_floor(Goal(None)) is None and safe_floor(None) is None


def test_carry_is_worked_out_from_the_base_target_so_it_never_snowballs():
    # Three big days in a row: each carry looks only at the day before and the BASE target, never at an earlier carry.
    assert carryovers_for_days(2000, [3000, 3000, 3000, 3000]) == [300, 300, 300]


def test_carryovers_line_up_with_the_days_after_the_first():
    assert carryovers_for_days(2000, [2200, 1800, 2100]) == [200, 0]


# --- the switch ---

def test_carry_over_is_on_by_default_and_can_be_switched_off_and_on(session):
    assert carryover_enabled(session, "1") is True
    set_carryover(session, "1", False)
    assert carryover_enabled(session, "1") is False
    set_carryover(session, "1", True)
    assert carryover_enabled(session, "1") is True


def test_switching_carry_over_off_leaves_the_roast_setting_alone(session):
    from app.reactions import roast_enabled
    set_carryover(session, "1", False)
    assert roast_enabled(session, "1") is True


# --- the home page ---

def today(client):
    return client.app.state.settings.today()


def eat(browser, days_ago: int, kcal: int, protein: int = 13):
    day = today(browser) - timedelta(days=days_ago)
    browser.post("/meals", data=item_form(day=day.isoformat(), calories=str(kcal), protein_g=str(protein)), headers=HTMX)


def set_goal(browser, **extra):
    assert browser.post("/goals/save", data={**GOAL, **extra}, headers=HTMX).status_code == 204


def test_after_an_over_day_the_ring_counts_down_from_a_lighter_target(logged_in):
    set_goal(logged_in)
    eat(logged_in, days_ago=1, kcal=2200)
    html = logged_in.get("/").text
    assert "data-carryover" in html and "200 lighter" in html
    assert "of 1,800" in html  # the ring's "of ..." line shows today's target, not 2,000


def test_no_note_and_the_normal_target_when_yesterday_was_fine(logged_in):
    set_goal(logged_in)
    eat(logged_in, days_ago=1, kcal=1900)
    html = logged_in.get("/").text
    assert "data-carryover" not in html and "of 2,000" in html


def test_no_note_without_a_goal(logged_in):
    eat(logged_in, days_ago=1, kcal=5000)
    assert "data-carryover" not in logged_in.get("/").text


def test_switched_off_means_the_full_target(logged_in):
    set_goal(logged_in)
    eat(logged_in, days_ago=1, kcal=2200)
    logged_in.post("/account/carryover", data={"on": "0"})
    html = logged_in.get("/").text
    assert "data-carryover" not in html and "of 2,000" in html


def test_carry_over_only_applies_to_today_older_days_show_the_normal_goal(logged_in):
    set_goal(logged_in)
    eat(logged_in, days_ago=3, kcal=2100)  # over, so the day after it WOULD have had a lighter target
    eat(logged_in, days_ago=2, kcal=1000)
    eat(logged_in, days_ago=1, kcal=2200)  # over, so today has a lighter target
    day_after_the_big_one = (today(logged_in) - timedelta(days=2)).isoformat()
    older = logged_in.get(f"/?day={day_after_the_big_one}").text
    assert "data-carryover" not in older and "of 2,000" in older
    assert "200 lighter" in logged_in.get("/").text  # while today does get it


def test_the_safe_minimum_protects_someone_with_a_low_goal(logged_in):
    set_goal(logged_in, calories="1250", weight_kg="60", height_cm="160", age="30", sex="female",
             activity="light", target_weight_kg="55", pace_kg_per_week="0.5")
    eat(logged_in, days_ago=1, kcal=3000)
    assert "of 1,200" in logged_in.get("/").text  # 15% would have been 187 off; the floor allows only 50


def test_the_roast_agrees_with_the_lighter_target(logged_in):
    set_goal(logged_in)
    eat(logged_in, days_ago=1, kcal=2300)  # today's target becomes 1,700
    eat(logged_in, days_ago=0, kcal=1600)
    saved = logged_in.post("/meals", data=item_form(day=today(logged_in).isoformat(), calories="300", protein_g="10"), headers=HTMX)
    url = saved.headers["hx-trigger"].split('"url": "')[1].split('"')[0]
    html = logged_in.get(url).text
    assert "Ring laal ho gayi!" in html  # 1,600 + 300 = 1,900 > 1,700, though it's under the base 2,000


def test_protein_target_is_never_reduced(logged_in):
    set_goal(logged_in)
    eat(logged_in, days_ago=1, kcal=2200)
    assert "/ 120 g" in logged_in.get("/").text


# --- the account page ---

def test_the_account_page_shows_the_switch_and_flips_it(logged_in):
    html = logged_in.get("/account").text
    assert "Carry-over" in html and switch_state(html, "Carry-over") == "true" and "15%" in html
    assert logged_in.post("/account/carryover", data={"on": "0"}).status_code == 303
    assert switch_state(logged_in.get("/account").text, "Carry-over") == "false"


def test_each_persons_carry_over_setting_is_their_own(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    priya.post("/account/carryover", data={"on": "0"})
    assert switch_state(rahul.get("/account").text, "Carry-over") == "true"


# --- the progress page ---

def test_the_verdict_still_judges_against_the_base_target(logged_in):
    set_goal(logged_in)
    for ago in (1, 2, 3):
        eat(logged_in, days_ago=ago, kcal=2400)  # 400 over every day
    html = logged_in.get("/progress").text
    assert "over your target" in html
    assert "2,400" in html and "2,000" in html


def test_the_chart_marks_days_that_had_a_lighter_target(logged_in):
    set_goal(logged_in)
    eat(logged_in, days_ago=3, kcal=2200)
    html = logged_in.get("/progress").text
    assert "Lighter target after an over day" in html


def test_no_marker_legend_when_carry_over_is_off(logged_in):
    set_goal(logged_in)
    eat(logged_in, days_ago=3, kcal=2200)
    logged_in.post("/account/carryover", data={"on": "0"})
    assert "Lighter target after an over day" not in logged_in.get("/progress").text


# --- chart geometry ---

def test_markers_sit_at_the_lighter_target_inside_their_days_slot():
    chart = calorie_chart(days(2000, 2000, 2000), 2000, carryovers=[0, 300, 0])
    (marker,) = chart.markers
    assert marker.day == days(0, 0, 0)[1][0] and marker.kcal == 1700
    assert marker.y > chart.target_y  # a lighter target is lower on the chart
    tick = chart.ticks[1].x
    assert marker.x1 < tick < marker.x2


def test_no_carryovers_means_no_markers_and_bars_still_use_the_base_target():
    chart = calorie_chart(days(2000, 2300), 2000)
    assert chart.markers == []
    assert [bar.level for bar in chart.bars] == ["on", "over"]


@pytest.mark.parametrize("carries", [[], None, [0, 0]])
def test_markers_ignore_missing_or_zero_carryovers(carries):
    assert calorie_chart(days(2000, 2000), 2000, carries).markers == []


# --- the toggles on the Account page ---

def test_each_setting_is_a_toggle_with_an_info_button_that_starts_closed(logged_in):
    html = logged_in.get("/account").text
    for title, key in (("Carry-over", "carryover"), ("Roast mode", "roast")):
        assert switch_state(html, title) == "true"
        assert f'aria-controls="{key}-info"' in html and 'aria-expanded="false"' in html
        assert re.search(rf'<div id="{key}-info" hidden ', html)  # the explanation exists but starts hidden


def test_the_info_buttons_are_wired_up_in_the_script(logged_in):
    script = logged_in.get("/static/app.js").text
    assert "data-info-toggle" in script and "aria-controls" in script and "aria-expanded" in script


def test_the_toggle_posts_the_opposite_value_so_clicking_flips_it(logged_in):
    html = logged_in.get("/account").text
    assert re.search(r'action="/account/carryover"[^>]*>\s*<input type="hidden" name="on" value="0">', html)
    logged_in.post("/account/carryover", data={"on": "0"})
    html = logged_in.get("/account").text
    assert re.search(r'action="/account/carryover"[^>]*>\s*<input type="hidden" name="on" value="1">', html)


def test_the_carry_over_info_says_it_only_applies_to_today(logged_in):
    assert "only applies to today" in logged_in.get("/account").text
