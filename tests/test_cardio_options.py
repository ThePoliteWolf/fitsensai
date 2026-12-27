"""Cardio mixes: the app fills the chosen time with different activities, each priced from the Compendium."""
import random
from pathlib import Path

import pytest
from sqlalchemy import select

from app import workouts
from app.activities import ACTIVITY_TYPES
from app.exercises import CARDIO, GUIDES, MOTIONS
from app.models import Activity
from tests.helpers import rows_of, saved_workout, set_weight, workout

CLIPS = Path(__file__).resolve().parents[1] / "app" / "static" / "exercises-3d" / "clips"
HOME = [12005, 12101, 12102, 12103]  # skipping and the bodyweight moves


def no_ai(*_):
    raise AssertionError("a cardio-only plan must not use the AI")


def plan(minutes, equipment="Full gym", previous=(), seed=0, **wish):
    prefs = workouts.Preferences(groups=[], minutes=minutes, equipment=equipment, level="Beginner",
                                 cardio=workouts.CardioRequest(minutes=minutes, effort="Easy", **wish))
    request = workouts.PlanRequest(preferences=prefs, previous=list(previous))
    return workouts.generate(request, no_ai, random.Random(seed))


def ids(routine):
    return [i.id for i in routine.cardio.intervals]


# --- the catalog ---

@pytest.mark.parametrize("option_id", CARDIO)
def test_every_cardio_option_is_complete(option_id):
    option = CARDIO[option_id]
    assert set(option.met) == {"Easy", "Moderate"} and option.met["Easy"] < option.met["Moderate"]
    assert option.activity in ACTIVITY_TYPES
    assert GUIDES[option_id] == option.guide and option_id in MOTIONS


@pytest.mark.parametrize("slug", sorted(set(MOTIONS.values())))
def test_every_3d_guide_ships_its_animation(slug):
    assert all((CLIPS / f"{slug}-{body}.bin").is_file() for body in ("male", "female")), slug


@pytest.mark.parametrize("equipment, pool", [
    ("Full gym", list(CARDIO)), ("Machines + cables", list(CARDIO)), ("Bodyweight", HOME), ("Dumbbells only", HOME),
])
def test_only_gym_plans_use_cardio_machines(equipment, pool):
    assert workouts.cardio_pool(equipment) == pool


# --- planning a mix ---

@pytest.mark.parametrize("equipment", ["Full gym", "Bodyweight"])
@pytest.mark.parametrize("minutes, split", [
    (7, [7]), (10, [5, 5]), (15, [5, 5, 5]), (20, [5, 5, 5, 5]), (30, [8, 8, 7, 7]), (45, [12, 11, 11, 11]),
])
def test_a_mix_fills_the_time_with_different_activities(equipment, minutes, split):
    mixes = set()
    for seed in range(20):
        routine = plan(minutes, equipment, seed=seed)
        mix = ids(routine)
        assert [i.minutes for i in routine.cardio.intervals] == split
        assert len(set(mix)) == len(mix) and set(mix) <= set(workouts.cardio_pool(equipment))
        assert routine.name == ("Cardio mix" if len(mix) > 1 else GUIDES[mix[0]].name)
        mixes.add(tuple(mix))
    assert len(mixes) > 1  # it really is random


@pytest.mark.parametrize("minutes, equipment", [(20, "Full gym"), (20, "Bodyweight"), (7, "Bodyweight")])
def test_new_variation_always_changes_the_mix(minutes, equipment):
    for seed in range(20):
        first = ids(plan(minutes, equipment, seed=seed))
        # The same seed deals the same mix again, so this takes the "must look different" path.
        assert ids(plan(minutes, equipment, previous=first, seed=seed)) != first


def test_a_named_activity_is_not_mixed():
    routine = plan(15, seed=1, id=12005)
    assert routine.name == "Skipping"
    assert routine.cardio.model_dump() == {"effort": "Easy", "intervals": [{"id": 12005, "minutes": 15}]}


def test_a_saved_routine_must_match_its_cardio_settings(logged_in):
    prefs = {"groups": [], "minutes": 20, "equipment": "Bodyweight", "level": "Beginner",
             "cardio": {"minutes": 20, "effort": "Easy"}}
    good = {"effort": "Easy", "intervals": [{"id": 12101, "minutes": 10}, {"id": 12005, "minutes": 10}]}
    routine = {"name": "Cardio mix", "moves": [], "preferences": prefs, "cardio": good}
    assert logged_in.post("/workouts/routines", json=routine).status_code == 200
    for cardio in (
        None,                                                   # no cardio at all
        {**good, "effort": "Moderate"},                         # a different effort
        {**good, "intervals": [{"id": 12101, "minutes": 15}]},  # 15 of the 20 minutes
        {**good, "intervals": [{"id": 12003, "minutes": 20}]},  # a treadmill at home
    ):
        assert logged_in.post("/workouts/routines", json={**routine, "cardio": cardio}).status_code == 422


# --- logging a mix ---

@pytest.mark.parametrize("intervals, effort, kcal, kind", [
    ([(12003, 30)], "Moderate", 255, "running"),            # 8.5 MET x 60 kg x 0.5 h
    ([(12004, 20)], "Easy", 70, "other"),                   # 3.5 MET
    ([(12003, 10), (12005, 10)], "Easy", 148, "other"),     # 6.5 and 8.3 MET for 10 min each; mixed types
    ([(12101, 10), (12102, 10)], "Moderate", 150, "hiit"),  # 7.5 MET; both circuit moves
])
def test_each_activity_counts_at_its_own_rate(logged_in, intervals, effort, kcal, kind):
    set_weight(logged_in, 60)
    cardio = {"effort": effort, "intervals": [{"id": i, "minutes": m} for i, m in intervals]}
    body = workout(name="Cardio mix", minutes=sum(m for _, m in intervals), moves=[], cardio=cardio)
    entry = saved_workout(logged_in, body)
    assert (entry["cardio"], entry["burned"]) == (cardio, kcal)
    with logged_in.app.state.session_factory() as session:
        assert session.scalar(select(Activity.kind).where(Activity.id == entry["id"])) == kind


@pytest.mark.parametrize("intervals", [
    [{"id": 12001, "minutes": 10}, {"id": 12001, "minutes": 10}],  # the same activity twice
    [{"id": 99999, "minutes": 20}],                                # not in the catalog
    [{"id": 11001, "minutes": 20}],                                # a warm-up, not cardio
    [],                                                            # nothing done
])
def test_only_different_catalog_activities_are_accepted(logged_in, intervals):
    cardio = {"effort": "Easy", "intervals": intervals}
    assert logged_in.post("/workouts/log", json=workout(minutes=20, moves=[], cardio=cardio)).status_code == 422


def test_a_plan_can_only_name_a_catalog_activity(logged_in):
    prefs = {"groups": [], "minutes": 20, "equipment": "Full gym", "level": "Beginner",
             "cardio": {"minutes": 20, "effort": "Easy", "id": 11001}}
    assert logged_in.post("/workouts/plan", json={"preferences": prefs}).status_code == 422


def test_the_workout_export_has_a_row_per_cardio_activity(logged_in):
    cardio = {"effort": "Easy", "intervals": [{"id": 12003, "minutes": 10}, {"id": 12101, "minutes": 5}]}
    saved_workout(logged_in, workout(name="Cardio mix", minutes=15, moves=[], cardio=cardio))
    rows = rows_of(logged_in.get("/account/export/workouts.csv"))
    assert [row[2:] for row in rows[1:]] == [["Treadmill run", "", "", "10", "Easy"],
                                             ["Jumping jacks", "", "", "5", "Easy"]]


# --- the planner page and the AI ---

def test_planner_asks_where_and_the_ai_knows_every_activity(logged_in):
    html = logged_in.get("/workouts").text
    assert 'name="cardio-place" value="Full gym"' in html and 'name="cardio-place" value="Bodyweight"' in html
    prompts = []

    def ask(prompt, text):
        prompts.append(prompt)
        if "groups" in prompt:  # plan mode: generic cardio names no activity, so the app mixes it
            return ('{"groups":[],"minutes":20,"level":"Beginner","equipment":"Bodyweight","exclude":[],'
                    '"cardio":{"minutes":20,"effort":"Easy"}}')
        return ('{"minutes":20,"moves":[],"cardio":{"effort":"Moderate",'
                '"intervals":[{"id":12003,"minutes":10},{"id":12005,"minutes":10}]}}')

    wish = workouts.interpret(workouts.Description(text="Ghar pe 20 minute cardio", mode="plan"), ask)
    log = workouts.interpret(workouts.Description(text="10 minute run, phir 10 minute skipping", mode="log"), ask)
    assert wish["cardio"] == {"minutes": 20, "effort": "Easy"}
    assert [i["id"] for i in log["cardio"]["intervals"]] == [12003, 12005]
    for option_id, option in CARDIO.items():
        assert all(f"{option_id} {option.guide.name}" in prompt for prompt in prompts)
