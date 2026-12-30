"""Home-page behaviour added by the redesign: ring, week strip, usuals, meal times."""

from datetime import timedelta

from tests.helpers import HTMX, item_form


def set_goal(client):
    form = {"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"}
    client.post("/goals/save", data=form, headers=HTMX)


def today(client):
    return client.app.state.settings.today()


def test_ring_shows_what_is_left(logged_in):
    set_goal(logged_in)
    day = today(logged_in).isoformat()
    logged_in.post("/meals", data=item_form(day=day, calories="500"), headers=HTMX)
    page = logged_in.get("/").text
    assert "1,500" in page
    assert "kcal left" in page


def test_ring_flips_to_over_when_goal_exceeded(logged_in):
    set_goal(logged_in)
    day = today(logged_in).isoformat()
    logged_in.post("/meals", data=item_form(day=day, calories="2500"), headers=HTMX)
    page = logged_in.get("/").text
    assert "kcal over" in page
    assert "stroke-rose-500" in page


def test_without_a_goal_the_ring_shows_eaten_and_nudges_to_set_goals(logged_in):
    page = logged_in.get("/").text
    assert "kcal eaten" in page
    assert "Set your daily goals" in page


def test_week_strip_has_seven_days_and_marks_the_selected_one(logged_in):
    page = logged_in.get("/").text
    assert page.count('aria-label="Choose day"') == 1
    assert page.count("/?day=") >= 7
    assert 'aria-current="date"' in page


def test_week_strip_follows_an_older_selected_day(logged_in):
    old = (today(logged_in) - timedelta(days=20)).isoformat()
    page = logged_in.get(f"/?day={old}").text
    assert f"/?day={old}" in page
    assert 'aria-current="date"' in page


def test_an_older_day_has_a_way_back_to_today(logged_in):
    old = (today(logged_in) - timedelta(days=20)).isoformat()  # far enough back that today isn't in the week strip
    page = logged_in.get(f"/?day={old}").text
    assert 'href="/"' in page and "Back to today" in page
    assert f'href="/?day={today(logged_in).isoformat()}"' not in page  # proof the strip alone couldn't get you home


def test_yesterday_also_offers_the_way_back(logged_in):
    yesterday = (today(logged_in) - timedelta(days=1)).isoformat()
    assert "Back to today" in logged_in.get(f"/?day={yesterday}").text


def test_today_itself_has_no_back_to_today_link(logged_in):
    assert "Back to today" not in logged_in.get("/").text


def test_future_days_are_clamped_to_today(logged_in):
    future = (today(logged_in) + timedelta(days=5)).isoformat()
    assert "Today" in logged_in.get(f"/?day={future}").text


def test_meal_shows_its_time_and_macro_totals(logged_in):
    day = today(logged_in).isoformat()
    logged_in.post("/meals", data=item_form(day=day), headers=HTMX)
    page = logged_in.get("/").text
    assert " am" in page.lower() or " pm" in page.lower()
    assert "P 13g" in page


def test_usual_foods_become_tap_to_add_chips(logged_in):
    assert "data-chip" not in logged_in.get("/").text
    logged_in.post("/meals", data=item_form(remember="1", day=today(logged_in).isoformat()), headers=HTMX)
    page = logged_in.get("/").text
    assert 'data-text="1 piece Boiled egg"' in page


def test_review_sheet_has_stepper_and_hides_raw_fields_in_details(logged_in):
    response = logged_in.post("/parse", data={"text": "2 eggs", "day": "2026-01-05"}, headers=HTMX)
    html = response.text
    assert "data-step" in html and "data-review" in html
    assert "<details" in html and 'name="calories"' in html
    assert "Add to log" in html


def test_review_sums_macros_before_rounding_across_foods(logged_in):
    logged_in.app.state.ask_llm = lambda system, text: (
        '{"items":[{"name":"Rice","quantity":100,"unit":"g","grams":100,'
        '"calories":130,"protein_g":2.69,"carbs_g":28.17,"fat_g":0.28},'
        '{"name":"Dal","quantity":1,"unit":"katori","grams":150,'
        '"calories":160,"protein_g":9.89,"carbs_g":24.17,"fat_g":0.34}]}'
    )
    sheet = logged_in.post("/parse", data={"text": "rice and dal", "day": today(logged_in).isoformat()}).text
    assert 'data-total>290</span>' in sheet
    assert 'data-macro-total="protein_g">12.6</span>' in sheet
    assert 'data-macro-total="carbs_g">52.3</span>' in sheet
    assert 'data-macro-total="fat_g">0.62</span>' in sheet


def test_goals_page_starts_with_only_the_cm_height_field_active(logged_in):
    html = logged_in.get("/goals").text
    ftin_panel = html.split('data-height-panel="ftin"')[1].split("</div>")[0]
    assert "hidden" in html.split('data-height-panel="ftin"')[1][:20]  # panel hidden on load
    assert ftin_panel.count("disabled") == 2  # so empty ft/in never get submitted


def test_hidden_attribute_is_restored_for_tailwind_display_utilities(logged_in):
    # Tailwind's `grid`/`flex` classes beat the browser's [hidden] rule; this CSS puts it back.
    assert "[hidden] { display: none !important; }" in logged_in.get("/static/app.css").text
