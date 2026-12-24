import re

import pytest

from app.reactions import POOLS, meal_tier, protein_share, react, roast_enabled, set_roast
from app.services import Totals
from tests.helpers import OFF_LIMITS

NOTHING = Totals(0, 0, 0, 0)


class Goal:  # just the two numbers react() reads
    def __init__(self, calories=2000, protein_g=120):
        self.calories, self.protein_g = calories, protein_g


def meal(calories, protein_g):
    return Totals(calories, protein_g, 0, 0)


# --- judging a meal ---

def test_protein_share_is_protein_calories_over_meal_calories():
    assert protein_share(400, 30) == 0.3  # 30 g x 4 kcal = 120 of 400
    assert protein_share(0, 10) == 0.0  # no division by zero


@pytest.mark.parametrize("calories, protein, tier, example", [
    (400, 55, "hero", "chicken breast and salad"),
    (300, 22.5, "hero", "exactly 30% and over 20 g"),
    (200, 18, "solid", "egg whites on toast: 36% protein but under 20 g, so solid, not hero"),
    (520, 26, "solid", "egg bhurji and 2 roti"),
    (450, 15, None, "regular dal-roti-sabzi: ordinary, no comment"),
    (850, 30, None, "pizza slices: heavy but 14% protein, not roast-worthy"),
    (600, 10, "roast", "2 samosas and chai"),
    (500, 14, "roast", "500 kcal and 11% protein: just inside the roast line"),
    (500, 15, None, "exactly 12% protein is not roasted"),
    (499, 5, None, "under 500 kcal is never roasted"),
    (120, 3, None, "chai: too small to judge"),
    (140, 25, None, "a tiny high-protein snack is too small to judge too"),
])
def test_meal_tiers(calories, protein, tier, example):
    assert meal_tier(calories, protein) == tier, example


# --- choosing the reaction ---

def test_roasts_can_be_switched_off_but_praise_stays():
    assert react(meal(600, 10), NOTHING, None, seed=0, roast=False) is None
    assert react(meal(400, 55), NOTHING, None, seed=0, roast=False).mood == "praise"


def test_ordinary_meals_get_no_reaction():
    assert react(meal(450, 15), NOTHING, Goal(), seed=0, roast=True) is None


def test_a_meal_that_turns_the_ring_red_gets_the_red_ring_roast():
    reaction = react(meal(600, 10), Totals(1800, 60, 0, 0), Goal(2000), seed=0, roast=True)
    assert reaction.title == "Ring laal ho gayi!" and "400" in reaction.text  # 2,400 - 2,000


def test_even_an_ordinary_meal_is_scolded_for_turning_the_ring_red():
    assert react(meal(450, 15), Totals(1800, 60, 0, 0), Goal(2000), seed=0, roast=True).mood == "roast"


def test_a_protein_rich_meal_that_turns_the_ring_red_is_not_scolded():
    reaction = react(meal(400, 55), Totals(1800, 30, 0, 0), Goal(2000), seed=0, roast=True)
    assert reaction.mood == "praise"


def test_the_red_ring_roast_respects_roast_mode_off():
    assert react(meal(450, 15), Totals(1800, 60, 0, 0), Goal(2000), seed=0, roast=False) is None


def test_once_already_over_budget_it_falls_back_to_the_meal_itself():
    reaction = react(meal(600, 10), Totals(2100, 60, 0, 0), Goal(2000), seed=0, roast=True)
    assert reaction.title == "Oye!"  # not "ring red" again for every later meal


def test_hitting_the_daily_protein_target_is_celebrated():
    reaction = react(meal(450, 15), Totals(1000, 110, 0, 0), Goal(protein_g=120), seed=0, roast=True)
    assert reaction.title == "Protein target done!" and "125" in reaction.text


def test_the_protein_target_is_only_celebrated_once():
    reaction = react(meal(450, 15), Totals(1000, 130, 0, 0), Goal(protein_g=120), seed=0, roast=True)
    assert reaction is None  # already past it before this ordinary meal


def test_without_goals_only_the_meal_is_judged():
    assert react(meal(600, 10), NOTHING, None, seed=0, roast=True).title == "Oye!"


def test_the_same_meal_always_gets_the_same_line():
    first = react(meal(600, 10), NOTHING, None, seed=7, roast=True)
    assert react(meal(600, 10), NOTHING, None, seed=7, roast=True) == first


def test_different_meals_get_variety():
    lines = {react(meal(600, 10), NOTHING, None, seed=seed, roast=True).text for seed in range(len(POOLS["roast"].lines))}
    assert len(lines) == len(POOLS["roast"].lines)


def test_messages_show_the_real_numbers():
    texts = [react(meal(1234, 20), NOTHING, None, seed=s, roast=True).text for s in range(len(POOLS["roast"].lines))]
    assert any("1,234" in t for t in texts) and any("20 g" in t for t in texts)


# --- the message library itself ---

def all_lines():
    return [(name, line) for name, pool in POOLS.items() for line in pool.lines]


def test_every_line_fills_in_cleanly():
    for name, line in all_lines():
        text = line.format(protein=30, calories="1,200", total_protein=125, over="300")
        assert "{" not in text and "}" not in text, (name, line)


def test_no_line_mentions_weight_or_bodies_or_skipping_meals():
    for name, line in all_lines():
        assert not re.search(OFF_LIMITS, line, re.IGNORECASE), (name, line)


def test_every_pool_has_a_valid_mood_and_icon():
    for name, pool in POOLS.items():
        assert pool.mood in ("praise", "roast") and pool.icon and pool.title, name


# --- the setting ---

def test_roast_mode_is_on_by_default(session):
    assert roast_enabled(session, "1") is True


def test_roast_mode_can_be_turned_off_and_on_again(session):
    set_roast(session, "1", False)
    assert roast_enabled(session, "1") is False
    set_roast(session, "1", True)
    assert roast_enabled(session, "1") is True


def test_roast_mode_is_per_person(session):
    set_roast(session, "1", False)
    assert roast_enabled(session, "2") is True
