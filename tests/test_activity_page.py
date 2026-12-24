"""The Activity section on the home page, through the real app."""

from datetime import timedelta

from tests.helpers import HTMX, item_form

GOAL = {"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"}
STATS = {"weight_kg": "70", "height_cm": "175", "age": "30", "sex": "male", "activity": "moderate",
         "target_weight_kg": "65", "pace_kg_per_week": "0.5"}


def today(client):
    return client.app.state.settings.today()


def add(browser, kind="walking", minutes="60", calories="", day=None):
    day = day or today(browser)
    return browser.post("/activities", headers=HTMX,
                        data={"day": day.isoformat(), "kind": kind, "minutes": minutes, "calories": calories})


def logged(kind_label: str, minutes: int) -> str:
    """The delete button that only exists for a session that was really logged (the dropdown lists every type)."""
    return f'aria-label="Delete activity: {kind_label}, {minutes} minutes"'


def ring(html: str) -> str:
    """Just the calorie-ring card of the home page."""
    start = html.index('aria-label="Daily summary"')
    return html[start:html.index("</section>", start)]


def with_goal_and_weight(browser):
    browser.post("/goals/save", data={**GOAL, **STATS}, headers=HTMX)  # goal weight 70 kg


# --- logging ---

def test_a_new_day_shows_nothing_logged_and_the_add_form(logged_in):
    html = logged_in.get("/").text
    assert "nothing logged" in html and "Add activity" in html


def test_estimate_uses_the_persons_weight(logged_in):
    with_goal_and_weight(logged_in)
    response = add(logged_in, "walking", "60")  # 3.5 x 70 x 1h = 245
    assert response.status_code == 200
    assert "245" in response.text and "kcal burned" in response.text and "60 min" in response.text


def test_typed_calories_override_the_estimate(logged_in):
    with_goal_and_weight(logged_in)
    html = add(logged_in, "walking", "60", calories="310").text
    assert "310" in html and "245" not in html


def test_the_days_total_adds_up(logged_in):
    with_goal_and_weight(logged_in)
    add(logged_in, "walking", "60")  # 245
    html = add(logged_in, "running", "30").text  # 9.0 x 70 x 0.5 = 315
    assert "560 kcal burned" in html
    assert html.count("kcal burned") == 3  # the heading plus each card, so burned never reads like eaten


def test_the_section_shows_up_on_the_home_page_after_a_reload(logged_in):
    with_goal_and_weight(logged_in)
    add(logged_in, "yoga", "45")
    assert logged("Yoga", 45) in logged_in.get("/").text


def test_a_weigh_in_is_used_instead_of_the_goal_weight(logged_in):
    with_goal_and_weight(logged_in)  # 70 kg
    logged_in.post("/weight", data={"weight_kg": "60", "day": today(logged_in).isoformat()})
    assert "210" in add(logged_in, "walking", "60").text  # 3.5 x 60 kg, not the goal weight's 245


# --- mistakes are explained inline, and what was typed is kept ---

def test_without_any_weight_the_person_is_asked_for_calories_or_a_weight(logged_in):
    response = add(logged_in, "walking", "30")
    assert response.status_code == 200  # 200 so HTMX swaps the message in
    assert "Progress page" in response.text and 'role="alert"' in response.text


def test_typed_calories_work_without_any_weight(logged_in):
    assert "280" in add(logged_in, "gym", "45", calories="280").text


def test_bad_input_shows_a_message_keeps_the_form_open_and_saves_nothing(logged_in):
    response = add(logged_in, "walking", "abc", calories="12")
    assert "minutes" in response.text
    assert "<details" in response.text and " open" in response.text.split("<details", 1)[1].split(">", 1)[0]
    assert 'value="abc"' in response.text and 'value="12"' in response.text
    assert "nothing logged" in logged_in.get("/").text


def test_future_days_are_refused(logged_in):
    tomorrow = today(logged_in) + timedelta(days=1)
    response = add(logged_in, "walking", "30", calories="100", day=tomorrow)
    assert "future" in response.text


def test_typed_text_is_escaped_when_shown_again(logged_in):
    response = add(logged_in, "walking", '"><script>alert(1)</script>')
    assert "<script>alert(1)</script>" not in response.text and "&lt;script&gt;" in response.text


# --- days ---

def test_each_day_has_its_own_list(logged_in):
    yesterday = today(logged_in) - timedelta(days=1)
    add(logged_in, "cycling", "30", calories="200", day=yesterday)
    assert logged("Cycling", 30) not in logged_in.get("/").text  # today is empty
    assert logged("Cycling", 30) in logged_in.get(f"/?day={yesterday.isoformat()}").text


def test_deleting_removes_just_that_session(logged_in):
    with_goal_and_weight(logged_in)
    add(logged_in, "walking", "60")
    add(logged_in, "yoga", "45")
    response = logged_in.post("/activities/1/delete", headers=HTMX, data={"day": today(logged_in).isoformat()})
    assert logged("Walking", 60) not in response.text and logged("Yoga", 45) in response.text


# --- the promise: it never touches the ring or any target ---

def test_logging_exercise_leaves_the_calorie_ring_exactly_as_it_was(logged_in):
    with_goal_and_weight(logged_in)
    logged_in.post("/meals", data=item_form(day=today(logged_in).isoformat(), calories="640"), headers=HTMX)
    before = ring(logged_in.get("/").text)
    assert "640" in before or "1,360" in before

    add(logged_in, "running", "60")
    add(logged_in, "hiit", "30", calories="999")

    assert ring(logged_in.get("/").text) == before


def test_exercise_does_not_change_the_goals_or_the_progress_page(logged_in):
    with_goal_and_weight(logged_in)
    goals_before = logged_in.get("/goals").text
    progress_before = logged_in.get("/progress").text
    add(logged_in, "running", "60")
    assert logged_in.get("/goals").text == goals_before
    assert logged_in.get("/progress").text == progress_before


# --- privacy ---

def test_other_people_never_see_your_sessions_and_cannot_delete_them(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    add(priya, "swimming", "40", calories="321")  # activity id 1

    assert "321" in priya.get("/").text
    assert "321" not in rahul.get("/").text

    rahul.post("/activities/1/delete", headers=HTMX, data={"day": today(rahul).isoformat()})
    assert "321" in priya.get("/").text


def test_a_persons_estimate_uses_their_own_weight_not_someone_elses(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    priya.post("/weight", data={"weight_kg": "60", "day": today(priya).isoformat()})
    rahul.post("/weight", data={"weight_kg": "90", "day": today(rahul).isoformat()})
    assert "210" in add(priya, "walking", "60").text  # 3.5 x 60
    assert "315" in add(rahul, "walking", "60").text  # 3.5 x 90


def test_deleting_an_account_removes_its_activity(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    add(priya, "walking", "30", calories="111")
    add(rahul, "walking", "30", calories="222")
    priya.post("/account/delete", data={"confirm": "DELETE"})
    assert "222" in rahul.get("/").text
