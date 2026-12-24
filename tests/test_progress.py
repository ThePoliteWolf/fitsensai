import math
from datetime import date

import pytest

from app.models import Goal
from app.progress import MIN_DAYS, assess, goal_direction, maintenance_estimate
from app.targets import BodyStats, maintenance_calories

TARGET = 2000


def days(*kcals: float) -> list[tuple[date, float]]:
    return [(date(2026, 1, 1 + i), kcal) for i, kcal in enumerate(kcals)]


def week(avg: float) -> list[tuple[date, float]]:
    return days(*[avg] * 7)


# --- not enough data ---

def test_needs_a_few_logged_days_before_judging():
    result = assess(TARGET, days(2000, 2000, 0, 0, 0, 0, 0))
    assert result.state == "need_data"
    assert result.days_logged == 2 and result.days_needed == MIN_DAYS
    assert "2 of the last 7" in result.detail
    assert result.average_kcal is None


def test_days_with_nothing_logged_are_ignored_not_counted_as_zero():
    result = assess(TARGET, days(2000, 0, 2000, 0, 2000, 0, 0))
    assert result.state == "on_track"
    assert result.average_kcal == 2000  # not dragged down by the empty days


# --- the three verdicts, and their exact edges (target 2000) ---

@pytest.mark.parametrize("average, state", [
    (2000, "on_track"),
    (2100, "on_track"),   # exactly +5%
    (1900, "on_track"),   # exactly -5%
    (2101, "close"),
    (1899, "close"),
    (2300, "close"),      # exactly +15%
    (1700, "close"),      # exactly -15%
    (2301, "off_track"),
    (1699, "off_track"),
])
def test_verdict_edges(average, state):
    assert assess(TARGET, week(average)).state == state


def test_headlines_say_which_way_and_how_far():
    assert assess(TARGET, week(2200)).headline == "A bit over your target"
    assert assess(TARGET, week(1750)).headline == "A bit under your target"
    assert assess(TARGET, week(2600)).headline == "Well over your target"
    assert assess(TARGET, week(1200)).headline == "Well under your target"
    assert assess(TARGET, week(2000)).headline == "You're on track"


def test_detail_gives_the_real_numbers():
    detail = assess(TARGET, week(2400)).detail
    assert "2,400" in detail and "400" in detail and "2,000" in detail and "above" in detail
    assert "below" in assess(TARGET, week(1500)).detail


def test_days_near_target_are_counted_individually():
    result = assess(TARGET, days(2000, 2150, 1850, 2400, 1500, 2050, 0))
    assert result.on_target_days == 4  # 2000, 2050, 2150 (+7.5%) and 1850 (-7.5%); 2400 and 1500 are too far


# --- what it means depends on where they're headed ---

@pytest.mark.parametrize("direction, average, expected", [
    ("lose", 2400, "slows your weight loss"),
    ("lose", 1400, "hard to keep up"),
    ("gain", 2400, "gain a little faster"),
    ("gain", 1400, "isn't enough to gain"),
    ("maintain", 2400, "creep up"),
    ("maintain", 1400, "drift down"),
])
def test_effect_sentence_follows_the_goal_direction(direction, average, expected):
    assert expected in assess(TARGET, week(average), direction=direction).detail


def test_unknown_direction_gets_no_effect_sentence_and_no_stray_space():
    detail = assess(TARGET, week(2400)).detail
    assert detail.endswith("target of 2,000.")


def test_goal_direction():
    assert goal_direction(80, 70) == "lose"
    assert goal_direction(60, 65) == "gain"
    assert goal_direction(70, 70.3) == "maintain"
    assert goal_direction(None, 70) is None
    assert goal_direction(70, None) is None


# --- the weekly estimate ---

def test_estimates_weekly_change_from_what_was_actually_eaten():
    result = assess(1700, week(1900), maintenance_kcal=2200)
    assert result.estimated_weekly_kg == -0.3  # (1900-2200) * 7 / 7700
    assert result.planned_weekly_kg == -0.5  # (1700-2200) * 7 / 7700


def test_no_estimate_without_a_maintenance_figure():
    result = assess(1700, week(1900))
    assert result.estimated_weekly_kg is None and result.planned_weekly_kg is None


def test_estimate_never_shows_negative_zero():
    result = assess(2200, week(2200), maintenance_kcal=2200)
    assert result.estimated_weekly_kg == 0
    assert math.copysign(1, result.estimated_weekly_kg) == 1


# --- maintenance from the saved goal ---

def goal_with(**overrides) -> Goal:
    values = dict(calories=1700, protein_g=100, carbs_g=180, fat_g=50, weight_kg=80.0, height_cm=175.0,
                  age=30, sex="male", activity="light", target_weight_kg=72.0, pace_kg_per_week=0.5)
    return Goal(owner="1", **{**values, **overrides})


def test_maintenance_uses_the_saved_body_stats():
    expected = maintenance_calories(BodyStats(80, 175, 30, "male", "light", 72, 0.5))
    assert maintenance_estimate(goal_with()) == expected


def test_a_recent_weigh_in_beats_the_weight_the_goal_started_with():
    assert maintenance_estimate(goal_with(), current_weight_kg=75.0) < maintenance_estimate(goal_with())


@pytest.mark.parametrize("missing", ["weight_kg", "height_cm", "age", "sex", "activity"])
def test_no_maintenance_when_targets_were_typed_by_hand(missing):
    assert maintenance_estimate(goal_with(**{missing: None})) is None
