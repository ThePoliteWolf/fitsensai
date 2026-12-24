"""The Meals section is collapsible: closed by default, unless there is nothing in it."""

import re
from datetime import timedelta

from tests.helpers import HTMX, item_form


def today(client):
    return client.app.state.settings.today()


def log_meal(browser, **overrides):
    day = today(browser).isoformat()
    assert browser.post("/meals", data=item_form(day=day, **overrides), headers=HTMX).status_code == 204


def meals_tag(html: str) -> str:
    """The opening <details id="meals" ...> tag, where an `open` attribute would show up."""
    return re.search(r'<details id="meals"[^>]*>', html).group(0)


def test_meals_start_closed_when_there_are_some(logged_in):
    log_meal(logged_in, raw_text="breakfast eggs")
    assert " open" not in meals_tag(logged_in.get("/").text)


def test_the_closed_header_still_says_how_many_were_logged(logged_in):
    log_meal(logged_in, raw_text="first")
    log_meal(logged_in, raw_text="second")
    assert "2 logged" in logged_in.get("/").text


def test_closing_the_list_does_not_remove_the_meals_from_the_page(logged_in):
    log_meal(logged_in, raw_text="breakfast eggs")
    assert "breakfast eggs" in logged_in.get("/").text  # it's there, just folded away


def test_the_list_is_labelled_by_its_heading(logged_in):
    html = logged_in.get("/").text
    assert 'aria-labelledby="meals-title"' in html and 'id="meals-title"' in html


def test_with_nothing_logged_it_starts_open_so_the_hint_is_visible(logged_in):
    html = logged_in.get("/").text
    assert " open" in meals_tag(html)
    assert "Nothing logged yet" in html and "0 logged" in html


def test_an_empty_older_day_also_starts_open(logged_in):
    log_meal(logged_in)  # today has a meal, so today is closed; an older day has none
    older = (today(logged_in) - timedelta(days=3)).isoformat()
    assert " open" in meals_tag(logged_in.get(f"/?day={older}").text)


def test_the_delete_form_is_marked_so_the_list_can_stay_open_after_a_delete(logged_in):
    log_meal(logged_in)
    assert "data-keep-meals-open" in logged_in.get("/").text


def test_the_script_keeps_the_list_open_once_and_ignores_a_cancelled_delete(logged_in):
    script = logged_in.get("/static/app.js").text
    assert "data-keep-meals-open" in script and "sessionStorage" in script
    assert "event.defaultPrevented" in script  # answering Cancel must not count as a delete
    assert "removeItem(KEEP_MEALS_OPEN_KEY)" in script  # one-shot, so the next visit starts closed
