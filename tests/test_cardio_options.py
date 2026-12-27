"""The cardio catalog: every option is plannable, loggable, priced from the Compendium and shown in 3D."""
from pathlib import Path

import pytest
from sqlalchemy import select

from app import workouts
from app.activities import ACTIVITY_TYPES
from app.exercises import CARDIO, GUIDES, MOTIONS
from app.models import Activity
from tests.helpers import saved_workout, set_weight, workout

CLIPS = Path(__file__).resolve().parents[1] / "app" / "static" / "exercises-3d" / "clips"


@pytest.mark.parametrize("option_id", CARDIO)
def test_every_cardio_option_is_complete(option_id):
    option = CARDIO[option_id]
    assert set(option.met) == {"Easy", "Moderate"} and option.met["Easy"] < option.met["Moderate"]
    assert option.activity in ACTIVITY_TYPES
    assert GUIDES[option_id] == option.guide
    # Something to watch: the movement itself, or every move of a circuit.
    shown = option.circuit or (option_id,)
    assert all(move in MOTIONS and move in GUIDES for move in shown)


@pytest.mark.parametrize("slug", sorted(set(MOTIONS.values())))
def test_every_3d_guide_ships_its_animation(slug):
    assert all((CLIPS / f"{slug}-{body}.bin").is_file() for body in ("male", "female")), slug


@pytest.mark.parametrize("option_id, effort, minutes, kcal, kind", [
    (12003, "Moderate", 30, 255, "running"),  # 8.5 MET x 60 kg x 0.5 h
    (12004, "Easy", 20, 70, "other"),         # 3.5 MET
    (12005, "Easy", 10, 83, "other"),         # 8.3 MET
    (12006, "Moderate", 20, 150, "hiit"),     # 7.5 MET
])
def test_cardio_only_session_uses_its_rate_and_activity_type(logged_in, option_id, effort, minutes, kcal, kind):
    set_weight(logged_in, 60)
    cardio = {"id": option_id, "minutes": minutes, "effort": effort}
    entry = saved_workout(logged_in, workout(name=CARDIO[option_id].guide.name, minutes=minutes, moves=[], cardio=cardio))
    assert (entry["cardio"], entry["burned"]) == (cardio, kcal)
    with logged_in.app.state.session_factory() as session:
        assert session.scalar(select(Activity.kind).where(Activity.id == entry["id"])) == kind


@pytest.mark.parametrize("option_id", [12101, 99999])  # a circuit move is not a cardio option on its own
def test_only_catalog_options_are_accepted(logged_in, option_id):
    cardio = {"id": option_id, "minutes": 20, "effort": "Easy"}
    assert logged_in.post("/workouts/log", json=workout(minutes=20, moves=[], cardio=cardio)).status_code == 422
    prefs = {"groups": [], "minutes": 20, "equipment": "Full gym", "level": "Beginner", "cardio": cardio}
    assert logged_in.post("/workouts/plan", json={"preferences": prefs}).status_code == 422


def test_planner_and_ai_prompts_offer_every_option(logged_in):
    html = logged_in.get("/workouts").text
    prompts = []

    def ask(prompt, text):
        prompts.append(prompt)
        if "groups" in prompt:
            return ('{"groups":[],"minutes":15,"level":"Beginner","equipment":"Full gym","exclude":[],'
                    '"cardio":{"id":12005,"minutes":15,"effort":"Easy"}}')
        return '{"minutes":20,"moves":[],"cardio":{"id":12006,"minutes":20,"effort":"Moderate"}}'

    plan = workouts.interpret(workouts.Description(text="Aaj 15 minute skipping", mode="plan"), ask)
    log = workouts.interpret(workouts.Description(text="20 minute home cardio kiya, thoda tez", mode="log"), ask)
    assert plan["cardio"]["id"] == 12005 and log["cardio"]["id"] == 12006
    for option_id, option in CARDIO.items():
        assert f'name="cardio-kind" value="{option_id}"' in html
        assert all(f"{option_id} {option.guide.name}" in prompt for prompt in prompts)
