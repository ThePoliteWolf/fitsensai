"""The reaction banner after "Add to log", and the roast switch, through the real app."""

import json
from urllib.parse import parse_qs, urlparse

from tests.helpers import HTMX, item_form, switch_state

GOAL = {"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"}


def today(client):
    return client.app.state.settings.today().isoformat()


def save(browser, calories, protein, raw_text="a meal"):
    """Saves a meal the way the review sheet does, and returns the URL the browser is sent to."""
    form = item_form(day=today(browser), calories=str(calories), protein_g=str(protein), raw_text=raw_text)
    response = browser.post("/meals", data=form, headers=HTMX)
    assert response.status_code == 204
    return json.loads(response.headers["hx-trigger"])["mealSaved"]["url"]


def test_after_saving_the_browser_is_sent_to_the_day_with_the_new_meal_marked(logged_in):
    url = save(logged_in, 600, 10)
    query = parse_qs(urlparse(url).query)
    assert query["day"] == [today(logged_in)] and query["saved"] == ["1"]


def test_a_calorie_bomb_gets_roasted_by_default(logged_in):
    html = logged_in.get(save(logged_in, 600, 10)).text
    assert 'data-reaction' in html and "Oye!" in html and 'role="status"' in html


def test_a_protein_rich_meal_gets_praise(logged_in):
    html = logged_in.get(save(logged_in, 400, 55)).text
    assert "Protein hero!" in html


def test_an_ordinary_meal_gets_no_banner(logged_in):
    assert "data-reaction" not in logged_in.get(save(logged_in, 450, 15)).text


def test_the_banner_only_appears_straight_after_saving(logged_in):
    save(logged_in, 600, 10)
    assert "data-reaction" not in logged_in.get("/").text  # a normal visit to the day: no banner


def test_turning_the_ring_red_is_called_out(logged_in):
    logged_in.post("/goals/save", data=GOAL, headers=HTMX)
    save(logged_in, 1800, 90)
    html = logged_in.get(save(logged_in, 600, 10)).text
    assert "Ring laal ho gayi!" in html and "400" in html


def test_roast_off_silences_roasts_but_keeps_praise(logged_in):
    logged_in.post("/account/roast", data={"on": "0"})
    assert "data-reaction" not in logged_in.get(save(logged_in, 600, 10)).text
    assert "Protein hero!" in logged_in.get(save(logged_in, 400, 55)).text


def test_the_account_page_shows_the_switch_on_by_default_and_flips_it(logged_in):
    html = logged_in.get("/account").text
    assert "Roast mode" in html and switch_state(html, "Roast mode") == "true"
    response = logged_in.post("/account/roast", data={"on": "0"})
    assert response.status_code == 303
    assert switch_state(logged_in.get("/account").text, "Roast mode") == "false"


def test_garbage_in_the_saved_parameter_is_ignored(logged_in):
    save(logged_in, 600, 10)
    for junk in ("abc", "-1", "1.5", "99999"):
        response = logged_in.get(f"/?day={today(logged_in)}&saved={junk}")
        assert response.status_code == 200 and "data-reaction" not in response.text


def test_nobody_gets_a_reaction_to_someone_elses_meal(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    url = save(priya, 600, 10, raw_text="priya samosas")  # meal id 1
    html = rahul.get(url).text
    assert "data-reaction" not in html and "priya samosas" not in html


def test_each_persons_roast_setting_is_their_own(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    priya.post("/account/roast", data={"on": "0"})
    assert "Oye!" in rahul.get(save(rahul, 600, 10)).text


def test_the_script_hides_the_banner_after_a_reload_and_can_dismiss_it(logged_in):
    script = logged_in.get("/static/app.js").text
    assert "searchParams.delete('saved')" in script and "replaceState" in script
    assert "data-dismiss-reaction" in script
