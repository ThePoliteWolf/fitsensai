import pytest

from app.activities import (
    ACTIVITY_TYPES, body_weight, build_activity, day_summary, delete_activity, estimate_calories, save_activity,
)
from app.services import save_goal
from app.targets import BodyStats, Targets
from app.weights import save_weight
from datetime import date

DAY = date(2026, 1, 5)


# --- the maths ---

def test_estimate_is_met_times_weight_times_hours():
    assert estimate_calories("walking", 60, 70) == 245  # 3.5 x 70 x 1h
    assert estimate_calories("running", 30, 70) == 315  # 9.0 x 70 x 0.5h
    assert estimate_calories("yoga", 45, 60) == 135  # 3.0 x 60 x 0.75h


def test_heavier_people_and_longer_sessions_burn_more():
    assert estimate_calories("walking", 30, 90) > estimate_calories("walking", 30, 60)
    assert estimate_calories("walking", 60, 70) > estimate_calories("walking", 30, 70)


def test_harder_activities_burn_more_than_gentler_ones():
    assert estimate_calories("running", 30, 70) > estimate_calories("walking", 30, 70)
    assert estimate_calories("walking", 30, 70) > estimate_calories("yoga", 30, 70)


def test_every_activity_type_has_a_label_and_a_sensible_intensity():
    for key, activity_type in ACTIVITY_TYPES.items():
        assert activity_type.label and 1.5 <= activity_type.met <= 12, key


# --- reading what was typed ---

def test_blank_calories_are_estimated_from_weight():
    new = build_activity("walking", "60", "", weight_kg=70)
    assert (new.kind, new.minutes, new.calories) == ("walking", 60, 245)


def test_typed_calories_win_over_the_estimate():
    assert build_activity("walking", "60", "310", weight_kg=70).calories == 310
    assert build_activity("walking", "60", "310,6", weight_kg=70).calories == 311  # comma decimal, rounded


def test_typed_calories_work_even_when_no_weight_is_known():
    assert build_activity("gym", "45", "280", weight_kg=None).calories == 280


def test_no_weight_and_no_calories_asks_for_one_of_them():
    with pytest.raises(ValueError, match="Progress page"):
        build_activity("gym", "45", "", weight_kg=None)


def test_unknown_activity_is_rejected():
    with pytest.raises(ValueError, match="Pick an activity"):
        build_activity("teleporting", "30", "", weight_kg=70)


@pytest.mark.parametrize("minutes", ["", "abc", "0", "-5", "601", "30.5", "1e3", " "])
def test_bad_minutes_are_rejected(minutes):
    with pytest.raises(ValueError, match="minutes"):
        build_activity("walking", minutes, "", weight_kg=70)


@pytest.mark.parametrize("calories", ["0", "-10", "5001", "abc", "nan", "inf"])
def test_bad_calories_are_rejected(calories):
    with pytest.raises(ValueError, match="between 1 and 5000"):
        build_activity("walking", "30", calories, weight_kg=70)


# --- which weight is used for the estimate ---

def test_body_weight_is_unknown_for_a_brand_new_person(session):
    assert body_weight(session, "1") is None


def test_body_weight_falls_back_to_the_weight_the_goals_were_made_from(session):
    save_goal(session, "1", Targets(2000, 120, 220, 60), BodyStats(80, 175, 30, "male", "moderate", 72, 0.5))
    assert body_weight(session, "1") == 80


def test_a_weigh_in_beats_the_goal_weight(session):
    save_goal(session, "1", Targets(2000, 120, 220, 60), BodyStats(80, 175, 30, "male", "moderate", 72, 0.5))
    save_weight(session, "1", DAY, 78.4)
    assert body_weight(session, "1") == 78.4


def test_each_persons_weight_is_their_own(session):
    save_weight(session, "1", DAY, 78.4)
    assert body_weight(session, "2") is None


# --- storing ---

def log(session, owner="1", day=DAY, kind="walking", minutes=30, calories=100):
    from app.activities import NewActivity
    return save_activity(session, owner, day, NewActivity(kind, minutes, calories))


def test_the_days_total_adds_up_in_the_order_logged(session):
    log(session, calories=120)
    log(session, kind="yoga", calories=80)
    summary = day_summary(session, "1", DAY)
    assert summary.burned == 200
    assert [a.kind for a in summary.items] == ["walking", "yoga"]


def test_days_and_people_are_kept_apart(session):
    log(session, day=DAY, calories=100)
    log(session, day=date(2026, 1, 6), calories=999)
    log(session, owner="2", day=DAY, calories=555)
    assert day_summary(session, "1", DAY).burned == 100


def test_an_empty_day_burned_nothing(session):
    summary = day_summary(session, "1", DAY)
    assert summary.items == [] and summary.burned == 0


def test_delete_only_removes_your_own_session(session):
    mine = log(session, calories=100)
    delete_activity(session, "2", mine.id)  # someone else tries
    assert day_summary(session, "1", DAY).burned == 100
    delete_activity(session, "1", mine.id)
    assert day_summary(session, "1", DAY).burned == 0
    delete_activity(session, "1", 9999)  # unknown id: quietly nothing
