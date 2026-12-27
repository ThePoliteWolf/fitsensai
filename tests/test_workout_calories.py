"""Workout calorie estimates across logging, editing, and voice interpretation."""
import json

import pytest

from app import workouts
from app.parser import ParseError
from tests.helpers import saved_workout as saved
from tests.helpers import set_weight
from tests.helpers import workout as payload


def test_estimate_and_watch_override_keep_original_weight_on_edit(logged_in):
    set_weight(logged_in, 70)
    body = payload()
    first = saved(logged_in, body)
    assert (first["burned"], first["training"], first["calories"]) == (123, "Strength training", None)
    set_weight(logged_in, 85)
    circuit = {**body, "training": "Circuit training"}
    updated = saved(logged_in, circuit, first["id"])
    assert (updated["burned"], updated["weight_kg"]) == (175, 70)
    watch = saved(logged_in, {**circuit, "calories": 201}, first["id"])
    assert watch["burned"] == watch["calories"] == 201
    assert saved(logged_in, circuit, first["id"])["burned"] == 175


def test_session_log_with_no_weight_or_exercise_breakdown(logged_in):
    body = payload(training="Circuit training", moves=[])
    entry = saved(logged_in, body)
    assert entry["burned"] == 0 and entry["calories"] is None
    assert saved(logged_in, {**body, "calories": 162}, entry["id"])["burned"] == 162
    assert logged_in.post("/workouts/log", json=payload(training="made up")).status_code == 422


def test_voice_log_reads_training_and_minutes_in_one_call():
    calls = []
    def ask(prompt, text):
        calls.append(text)
        return '{"training":"Circuit training","minutes":30,"moves":[]}'
    description = workouts.Description(text="Aaj 30 minute circuit training ki", mode="log")
    assert workouts.interpret(description, ask) == {"training": "Circuit training", "minutes": 30, "moves": []}
    assert calls == [description.text]
    with pytest.raises(ParseError):
        workouts.interpret(description, lambda *_: '{"moves":[]}')


def test_cardio_plan_save_reuse_and_log_without_reps(logged_in):
    wish = {"minutes": 20, "effort": "Moderate"}
    prefs = {"groups": [], "minutes": 20, "equipment": "Full gym", "level": "Beginner", "cardio": wish}
    result = logged_in.post("/workouts/plan", json={"preferences": prefs}).json()
    assert result["plan"]["moves"] == []
    assert result["plan"]["preferences"]["cardio"] == {**wish, "id": None}  # no activity named, so it is mixed
    routine = logged_in.post("/workouts/routines", json=result["plan"]).json()
    replay = logged_in.post("/workouts/plan", json={"preferences": prefs}).json()
    assert (replay["id"], replay["plan"]["cardio"]) == (routine["id"], result["plan"]["cardio"])  # same mix again
    set_weight(logged_in, 60)
    cardio = {"effort": "Moderate", "intervals": [{"id": 12001, "minutes": 20}]}
    entry = saved(logged_in, payload(minutes=20, moves=[], cardio=cardio))
    assert (entry["cardio"], entry["burned"]) == (cardio, 100)
    body = payload(minutes=30, cardio=cardio)
    assert saved(logged_in, body)["burned"] == 135
    assert logged_in.post("/workouts/log", json={**body, "minutes": 15}).status_code == 422


def test_cardio_finisher_reserves_strength_time():
    prefs = workouts.Preferences(groups=["Chest"], minutes=30, equipment="Full gym", level="Beginner",
                                 cardio=workouts.CardioRequest(minutes=10, effort="Easy"))
    def ask(prompt, payload):
        assert json.loads(payload)["settings"]["minutes"] == 20
        return '{"moves":[{"id":75,"reps":8,"sets":2,"rest":60}]}'
    routine = workouts.generate(workouts.PlanRequest(preferences=prefs), ask)
    assert routine.cardio.minutes == 10
    assert [m.id for m in routine.moves] == [75]
