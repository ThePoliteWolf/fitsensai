"""First visits, temporary guest examples and the transition to saved goals."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app import activities, coach, services
from app.models import User
from tests.conftest import sign_in
from tests.helpers import HTMX, item_form

STATS = dict(weight_kg="72", height_cm="170", age="30", sex="female", activity="light", pace_kg_per_week="0.5")
TARGETS = dict(calories="2100", protein_g="110", carbs_g="235", fat_g="80")


def test_welcome_is_only_for_the_first_visit(client):
    sign_in(client)
    first = client.get("/").text
    assert 'id="welcome"' in first and "Skip for now" in first
    for choice in ("lose", "muscle", "maintain"):
        assert f'href="/goals?focus={choice}"' in first
    assert 'id="welcome"' not in client.get("/").text
    client.post("/logout")
    sign_in(client)
    assert 'id="welcome"' not in client.get("/").text
    assert "Set your daily goals" in client.get("/").text


@pytest.mark.parametrize(("focus", "target", "expected"), [
    ("maintain", "82", 72), ("muscle", "", 72), ("muscle", "76", 76), ("lose", "65", 65),
])
def test_focus_prepares_an_editable_estimate_without_saving(logged_in, focus, target, expected):
    page = logged_in.get("/goals", params={"focus": focus}).text
    assert f'value="{focus}" selected' in page
    result = logged_in.post("/goals/calculate", data={**STATS, "focus": focus, "target_weight_kg": target})
    assert f'name="target_weight_kg" value="{expected}.0"' in result.text
    assert 'name="calories"' in result.text
    assert "kcal eaten" in logged_in.get("/").text


def test_invalid_direction_preserves_the_manual_form(logged_in):
    response = logged_in.post("/goals/calculate", data={**STATS, "focus": "lose", "target_weight_kg": "78"})
    assert response.headers["hx-retarget"] == "#calc-error"
    assert "below your current weight" in response.text


def test_guest_examples_are_temporary_and_personal_goals_take_priority(client, app):
    client.post("/auth/guest")
    today = app.state.settings.today().isoformat()
    home = client.get("/").text
    assert 'id="welcome"' not in home and "Personalise my goals" in home
    assert all(text in home for text in ["of 2,000", "/ 120 g", "/ 245 g", "/ 60 g"])
    assert 'value="2000"' not in client.get("/goals").text
    for path in ("/coach", "/progress", "/recap"):
        assert "Using sample goals" in client.get(path).text
    with app.state.session_factory() as db:
        owner = db.scalar(select(User)).owner
        assert services.get_goal(db, owner) is None
        assert activities.body_weight(db, owner) is None
        assert coach.get_diet(db, owner) is None
    client.post("/meals", data=item_form(day=today, calories="500"), headers=HTMX)
    assert "1,500" in client.get("/").text
    client.post("/account/diet", data={"diet": "veg"})
    assert "Get meal ideas" in client.get("/coach").text
    saved = client.post("/goals/save", data={**TARGETS, "diet": "veg_egg"}, headers=HTMX)
    assert saved.status_code == 204
    for path in ("/", "/coach", "/progress", "/recap"):
        assert "Using sample goals" not in client.get(path).text
    assert "1,600" in client.get("/").text
    assert "Veg + egg" in client.get("/coach").text
    with app.state.session_factory() as db:
        assert coach.get_diet(db, owner) == "veg_egg"
    client.post("/logout")
    with app.state.session_factory() as db:
        assert services.get_goal(db, owner) is None
        assert coach.get_diet(db, owner) is None


def test_invalid_goal_cannot_save_a_preference(logged_in):
    response = logged_in.post("/goals/save", data={**TARGETS, "calories": "0", "diet": "veg"})
    assert "role=\"alert\"" in response.text
    assert "Choose your diet" in logged_in.get("/coach").text
    assert "kcal eaten" in logged_in.get("/").text


def test_voice_guest_uses_a_labeled_sample_even_after_yesterdays_overage(client, app):
    response = client.post("/auth/guest?voice=true")
    assert response.headers["location"] == "/#meal-field"
    today = app.state.settings.today()
    yesterday = (today - timedelta(days=1)).isoformat()
    client.post("/meals", data=item_form(day=yesterday, calories="2800"), headers=HTMX)
    assert "of 2,000" in client.get("/").text
    response = client.post("/parse", data={"text": "2 eggs", "day": today.isoformat(), "reply_language": "en-IN"})
    token = response.text.split('data-talk-back="/talk-back/')[1].split('"')[0]
    with app.state.session_factory() as db:
        owner = db.scalar(select(User)).owner
    assert "1,845 calories below the sample target" in app.state.talk_back.get(owner, token).english
