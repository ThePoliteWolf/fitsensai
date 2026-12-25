import json
import re
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, inspect

from app import coach, coach_web
from app.db import add_missing_columns
from app.parser import ParseError
from app.services import Totals
from tests.helpers import HTMX, item_form


def test_coach_requires_a_diet_and_goals(app, logged_in):
    def no_provider_call():
        return lambda *_: pytest.fail("The coach called Sarvam before setup")

    app.dependency_overrides[coach_web.get_coach_asker] = no_provider_call
    assert "Choose your diet" in logged_in.post("/coach").text
    selected = logged_in.post("/account/diet", data={"diet": "veg_egg", "destination": "coach"})
    assert selected.status_code == 303
    assert selected.headers["location"] == "/coach"
    assert "Set daily targets" in logged_in.post("/coach").text
    assert re.search(r'name="diet" value="veg_egg"[^>]*\bchecked\b', logged_in.get("/account").text)
    assert logged_in.post("/account/diet", data={"diet": "unsupported"}).status_code == 422


def test_saved_meals_and_preferences_are_scoped_to_the_signed_in_user(app, logged_in, browser_for):
    other = browser_for("other@example.com")
    today = app.state.settings.today()
    logged_in.post("/account/roast", data={"on": "0"})
    logged_in.post("/account/diet", data={"diet": "veg"})
    other.post("/account/diet", data={"diet": "non_veg"})
    assert re.search(r'name="diet" value="veg"[^>]*\bchecked\b', logged_in.get("/account").text)
    assert 'aria-checked="false" aria-label="Roast mode"' in logged_in.get("/account").text
    logged_in.post("/goals/save", data={"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"})
    logged_in.post("/account/carryover", data={"on": "0"})
    logged_in.post("/meals", data=item_form(day=today.isoformat(), remember="1", name="My usual"))
    logged_in.post("/meals", data=item_form(day=(today - timedelta(days=1)).isoformat(), calories="900"))
    other.post("/meals", data=item_form(day=today.isoformat(), calories="850", remember="1", name="Other usual"))

    def fake_coach():
        def ask(_system, body):
            request = json.loads(body)
            assert request["diet"] == "Veg"
            assert request["remaining"] == {"calories": 1845, "protein_g": 107, "carbs_g": 219, "fat_g": 49}
            assert request["usual_foods"] == ["My usual"]
            assert all(option["diet"] == "veg" for option in request["options"])
            return '{"meal_ids":["moong-chilla","paneer-roti"]}'

        return ask

    app.dependency_overrides[coach_web.get_coach_asker] = fake_coach
    result = logged_in.post("/coach", headers=HTMX)
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert "Moong dal chilla" in result.text and "Paneer bhurji and roti" in result.text
    assert "Other usual" not in result.text
    assert "Set daily targets" in other.get("/coach").text


@pytest.mark.parametrize(("diet", "allowed"), [
    ("veg", {"veg"}),
    ("veg_egg", {"veg", "veg_egg"}),
    ("non_veg", {"veg", "veg_egg", "non_veg"}),
])
def test_coach_can_offer_choices_even_when_calorie_target_has_been_reached(diet, allowed):
    def ask(_system, body):
        options = json.loads(body)["options"]
        assert {option["diet"] for option in options} == allowed
        return json.dumps({"meal_ids": [option["id"] for option in options[:2]]})

    assert len(coach.suggest_meals(diet, Totals(), Totals(calories=2000), [], ask)) == 2


def test_veg_coach_rejects_incompatible_model_choices():
    with pytest.raises(ParseError, match="didn’t return usable options"):
        coach.suggest_meals(
            "veg", Totals(calories=850), Totals(), [],
            lambda *_: '{"meal_ids":["paneer-roti","chicken-roti"]}',
        )


def test_existing_preferences_receive_a_nullable_diet_column():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE preferences (owner TEXT PRIMARY KEY, roast BOOLEAN, carryover BOOLEAN)"
        )
        conn.exec_driver_sql("INSERT INTO preferences VALUES ('existing', 0, 1)")
    add_missing_columns(engine)
    assert next(column for column in inspect(engine).get_columns("preferences") if column["name"] == "diet")["nullable"]
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT roast, carryover, diet FROM preferences").one() == (0, 1, None)
