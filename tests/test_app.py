import json

from tests.helpers import HTMX, item_form


# --- login gate (the sign-in flow itself is covered in test_auth.py) ---

def test_tour_is_public_but_daily_logs_require_login(client):
    tour = client.get("/")
    assert tour.status_code == 200 and 'data-page="landing"' in tour.text
    assert 'action="/auth/guest"' in tour.text and 'data-page="home"' not in tour.text
    assert 'href="/login"' not in tour.text
    response = client.get("/?day=2026-01-05")
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_htmx_requests_get_a_full_page_redirect_header(client):
    response = client.post("/parse", data={"text": "eggs", "day": "2026-01-05"}, headers=HTMX)
    assert response.status_code == 401
    assert response.headers["hx-redirect"] == "/login"


def test_login_then_home_loads(logged_in):
    response = logged_in.get("/")
    assert response.status_code == 200 and 'data-page="home"' in response.text


# --- meals ---

def test_parse_shows_editable_preview(logged_in):
    response = logged_in.post("/parse", data={"text": "2 eggs", "day": "2026-01-05"}, headers=HTMX)
    assert response.status_code == 200
    assert 'name="calories"' in response.text
    assert "Boiled egg" in response.text


def test_parse_reports_llm_problems_gently(logged_in):
    logged_in.app.state.ask_llm = lambda s, t: "garbage"
    response = logged_in.post("/parse", data={"text": "2 eggs", "day": "2026-01-05"}, headers=HTMX)
    assert response.status_code == 200
    assert "Try rephrasing" in response.text
    # The error belongs next to the text box, not inside the (closed) review sheet.
    assert response.headers["hx-retarget"] == "#parse-error"


def test_save_meal_then_see_it_on_that_day(logged_in):
    response = logged_in.post("/meals", data=item_form(), headers=HTMX)
    assert response.status_code == 204
    assert json.loads(response.headers["hx-trigger"]) == {"mealSaved": {"url": "/?day=2026-01-05&saved=1"}}

    page = logged_in.get("/?day=2026-01-05").text
    assert "2 eggs" in page
    assert "155" in page


def test_save_with_bad_numbers_shows_error_and_saves_nothing(logged_in):
    response = logged_in.post("/meals", data=item_form(calories="-5"), headers=HTMX)
    assert response.status_code == 200
    assert "Can&#39;t save" in response.text
    assert "2 eggs" not in logged_in.get("/?day=2026-01-05").text


def test_failed_save_does_not_announce_success(logged_in):
    response = logged_in.post("/meals", data=item_form(calories="-5"), headers=HTMX)
    assert "hx-trigger" not in response.headers  # so the browser keeps the user's draft


def test_home_page_has_a_draft_box_and_the_script_is_served(logged_in):
    assert "data-draft" in logged_in.get("/").text
    script = logged_in.get("/static/app.js")
    assert script.status_code == 200
    assert "mealSaved" in script.text


def test_remembered_food_is_used_by_the_next_parse(logged_in):
    logged_in.post("/meals", data=item_form(calories="120", remember="1"), headers=HTMX)
    response = logged_in.post("/parse", data={"text": "2 eggs", "day": "2026-01-06"}, headers=HTMX)
    assert 'value="120"' in response.text
    assert "saved numbers" in response.text


def test_delete_meal(logged_in):
    logged_in.post("/meals", data=item_form(), headers=HTMX)
    assert "2 eggs" in logged_in.get("/?day=2026-01-05").text
    logged_in.post("/meals/1/delete", data={"day": "2026-01-05"})
    assert "2 eggs" not in logged_in.get("/?day=2026-01-05").text


# --- goals ---

STATS = {
    "weight_kg": "80", "target_weight_kg": "72", "height_cm": "", "height_ft": "5",
    "height_in": "9", "age": "30", "sex": "male", "activity": "moderate", "pace_kg_per_week": "0.5",
}


def test_calculate_accepts_feet_and_inches(logged_in):
    response = logged_in.post("/goals/calculate", data=STATS, headers=HTMX)
    assert response.status_code == 200
    assert 'name="calories"' in response.text
    assert 'name="height_cm" value="175.3"' in response.text


def test_calculate_rejects_silly_input(logged_in):
    response = logged_in.post("/goals/calculate", data={**STATS, "age": "3"}, headers=HTMX)
    assert "Check your details" in response.text


def test_save_goals_shows_progress_targets_on_home(logged_in):
    form = {"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"}
    response = logged_in.post("/goals/save", data=form, headers=HTMX)
    assert response.status_code == 204
    assert "of 2,000" in logged_in.get("/").text


def test_save_goals_remembers_body_stats(logged_in):
    calculated = logged_in.post("/goals/calculate", data=STATS, headers=HTMX).text
    assert 'name="weight_kg" value="80.0"' in calculated
    form = {"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60",
            "weight_kg": "80", "height_cm": "175.3", "age": "30", "sex": "male",
            "activity": "moderate", "target_weight_kg": "72", "pace_kg_per_week": "0.5"}
    assert logged_in.post("/goals/save", data=form, headers=HTMX).status_code == 204
    assert 'value="80.0"' in logged_in.get("/goals").text
