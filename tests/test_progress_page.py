"""The Progress page and weight log, through the real app."""

from datetime import timedelta

from tests.helpers import HTMX, item_form

GOAL = {"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"}
STATS = {"weight_kg": "80", "height_cm": "175", "age": "30", "sex": "male", "activity": "moderate",
         "target_weight_kg": "72", "pace_kg_per_week": "0.5"}


def today(client):
    return client.app.state.settings.today()


def set_goal(browser, **extra):
    assert browser.post("/goals/save", data={**GOAL, **extra}, headers=HTMX).status_code == 204


def eat(browser, days_ago: int, kcal: int):
    day = today(browser) - timedelta(days=days_ago)
    browser.post("/meals", data=item_form(day=day.isoformat(), calories=str(kcal)), headers=HTMX)


def weigh(browser, kg: str, days_ago: int = 0):
    day = (today(browser) - timedelta(days=days_ago)).isoformat()
    return browser.post("/weight", data={"weight_kg": kg, "day": day})


def progress(browser) -> str:
    return browser.get("/progress").text


# --- the verdict ---

def test_without_goals_the_page_asks_for_them_but_weight_still_works(logged_in):
    html = progress(logged_in)
    assert "Set your goals first" in html and 'href="/goals"' in html
    assert 'name="weight_kg"' in html


def test_with_a_goal_but_no_food_it_says_it_needs_more_days(logged_in):
    set_goal(logged_in)
    assert "Not enough days yet" in progress(logged_in)


def test_three_full_days_at_target_is_on_track(logged_in):
    set_goal(logged_in)
    for days_ago in (1, 2, 3):
        eat(logged_in, days_ago, 2000)
    html = progress(logged_in)
    assert "You&#39;re on track" in html
    assert "Bar chart of calories" in html
    assert "nothing logged" in html  # the accessible table also lists the empty days


def test_todays_unfinished_day_does_not_count(logged_in):
    set_goal(logged_in)
    for days_ago in (1, 2, 3):
        eat(logged_in, days_ago, 2000)
    eat(logged_in, 0, 9000)  # a huge meal today must not drag the verdict
    assert "You&#39;re on track" in progress(logged_in)


def test_calorie_chart_shows_the_target_in_the_axis_and_the_legend(logged_in):
    set_goal(logged_in)
    for days_ago in (1, 2, 3):
        eat(logged_in, days_ago, 2000)
    html = progress(logged_in)
    assert ">2,000</text>" in html  # the axis label, in the margin where no bar can cover it
    assert "Your target (2,000)" in html  # and the legend explains the dashed line


def test_eating_too_much_is_called_out_with_the_numbers(logged_in):
    set_goal(logged_in, **STATS)
    for days_ago in (1, 2, 3):
        eat(logged_in, days_ago, 2600)
    html = progress(logged_in)
    assert "Well over your target" in html
    assert "slows your weight loss" in html  # goal is 80 -> 72 kg
    assert "At this pace you" in html  # weekly estimate, available because body stats were saved


def test_estimate_says_when_it_matches_the_plan(logged_in):
    set_goal(logged_in, **STATS)
    for days_ago in (1, 2, 3):
        eat(logged_in, days_ago, 2000)  # exactly the 2000 kcal target
    html = progress(logged_in)
    assert "which matches your plan" in html and "Your plan:" not in html


def test_no_weekly_estimate_when_targets_were_typed_by_hand(logged_in):
    set_goal(logged_in)
    for days_ago in (1, 2, 3):
        eat(logged_in, days_ago, 2000)
    assert "At this pace" not in progress(logged_in)


# --- logging weight ---

def test_saving_a_weight_shows_it_in_the_list(logged_in):
    assert weigh(logged_in, "72.4").status_code == 303
    html = progress(logged_in)
    assert "72.4 kg" in html and "Recent weigh-ins" in html


def test_a_comma_decimal_and_a_second_save_for_the_same_day_replace_the_first(logged_in):
    weigh(logged_in, "73")
    weigh(logged_in, "72,5")
    html = progress(logged_in)
    assert "72.5 kg" in html and "73 kg" not in html


def test_bad_weights_are_rejected_with_a_message_and_nothing_is_saved(logged_in):
    for bad in ("", "abc", "10", "999", "nan"):
        response = weigh(logged_in, bad)
        assert response.status_code == 400 and "between 25 and 400" in response.text
    assert "Recent weigh-ins" not in progress(logged_in)


def test_a_rejected_weight_keeps_what_was_typed(logged_in):
    response = logged_in.post("/weight", data={"weight_kg": "7x2", "day": "2026-01-05"})
    assert response.status_code == 400
    assert 'value="7x2"' in response.text and 'value="2026-01-05"' in response.text


def test_what_was_typed_is_escaped_when_shown_again(logged_in):
    response = logged_in.post("/weight", data={"weight_kg": '"><script>alert(1)</script>', "day": ""})
    assert response.status_code == 400
    assert "<script>alert(1)</script>" not in response.text
    assert "&lt;script&gt;" in response.text


def test_future_and_invalid_dates_are_rejected(logged_in):
    tomorrow = (today(logged_in) + timedelta(days=1)).isoformat()
    future = logged_in.post("/weight", data={"weight_kg": "70", "day": tomorrow})
    assert future.status_code == 400 and "future" in future.text
    junk = logged_in.post("/weight", data={"weight_kg": "70", "day": "not-a-date"})
    assert junk.status_code == 400 and "isn&#39;t valid" in junk.text


def test_weights_always_show_one_decimal(logged_in):
    weigh(logged_in, "81", days_ago=1)
    weigh(logged_in, "80.2")
    html = progress(logged_in)
    assert "81.0 kg" in html and "80.2 kg" in html
    assert "81 kg" not in html


def test_the_trend_chart_needs_two_weigh_ins(logged_in):
    weigh(logged_in, "80")
    assert "Add at least two weigh-ins" in progress(logged_in)
    weigh(logged_in, "79", days_ago=7)
    html = progress(logged_in)
    assert "Line chart of your weight" in html and "Add at least two weigh-ins" not in html


def test_change_and_distance_to_goal_are_shown(logged_in):
    set_goal(logged_in, **STATS)  # goal weight 72
    weigh(logged_in, "81", days_ago=6)
    weigh(logged_in, "80", days_ago=0)
    html = progress(logged_in)
    assert "-1.0 kg" in html and "in 7 days" in html
    assert "8 kg to lose" in html


def test_deleting_a_weigh_in(logged_in):
    weigh(logged_in, "72.4")
    assert logged_in.post("/weight/1/delete").status_code == 303
    assert "72.4 kg" not in progress(logged_in)


def test_the_home_page_links_to_progress(logged_in):
    assert 'href="/progress"' in logged_in.get("/").text


# --- privacy ---

def test_weights_and_verdicts_are_private_to_each_person(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    set_goal(priya)
    for days_ago in (1, 2, 3):
        eat(priya, days_ago, 2000)
    weigh(priya, "61.3")

    rahuls_page = progress(rahul)
    assert "61.3" not in rahuls_page
    assert "Set your goals first" in rahuls_page  # Rahul has no goal, and Priya's isn't his


def test_you_cannot_delete_someone_elses_weigh_in(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    weigh(priya, "61.3")  # entry id 1
    rahul.post("/weight/1/delete")
    assert "61.3 kg" in progress(priya)


def test_deleting_the_account_removes_weigh_ins(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    weigh(priya, "61.3")
    weigh(rahul, "80")
    priya.post("/account/delete", data={"confirm": "DELETE"})
    assert "80.0 kg" in progress(rahul)
