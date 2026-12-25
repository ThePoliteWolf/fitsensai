"""Light / dark / device themes and the brand palette. The switching itself happens in the browser (theme.js);
here we make sure every page is wired up for it and that nothing slips back to hard-coded colours."""

import re
from pathlib import Path

from tests.test_carryover import set_goal

TEMPLATES = Path(__file__).resolve().parent.parent / "app" / "templates"
STATIC = Path(__file__).resolve().parent.parent / "app" / "static"

# Green that MEANS something (success / praise / "near target"). Everything else uses the brand colour.
SEMANTIC_GREEN_FILES = {"_calorie_chart.html", "_verdict.html", "_reaction.html", "recap.html"}


def test_every_page_loads_theme_js_before_the_page_paints(logged_in):
    for url in ("/", "/account", "/progress", "/goals"):
        html = logged_in.get(url).text
        assert re.search(r'<script src="/static/theme\.js\?v=\d+"></script>', html)  # no `defer`: it must run before first paint
        assert html.index("/static/theme.js") < html.index("<body")


def test_the_login_page_is_themed_too(client):
    assert "/static/theme.js" in client.get("/login").text


def test_tailwind_dark_variants_follow_the_class_not_just_the_device(logged_in):
    css = logged_in.get("/static/tailwind.css").text
    assert ":is(.dark *)" in css  # dark: classes switch on with the class theme.js puts on <html>...
    assert "prefers-color-scheme" not in css  # ...not only with the device setting


def test_the_home_page_has_a_quick_toggle_and_the_account_page_has_all_three_choices(logged_in):
    assert "data-theme-toggle" in logged_in.get("/").text
    account = logged_in.get("/account").text
    assert {"system", "light", "dark"} <= set(re.findall(r'data-theme-set="(\w+)"', account))


def test_theme_js_remembers_the_choice_follows_the_device_and_updates_the_toolbar_colour(logged_in):
    script = logged_in.get("/static/theme.js").text
    for needle in ("localStorage", "prefers-color-scheme", "theme-color", "classList.toggle('dark'", "aria-pressed"):
        assert needle in script


def test_the_toolbar_colour_is_a_single_tag_the_script_can_update(logged_in):
    html = logged_in.get("/").text
    assert len(re.findall(r'<meta name="theme-color"', html)) == 1


def test_the_palette_is_defined_in_one_place_with_every_shade_the_templates_use():
    css = (STATIC / "app.css").read_text()
    defined = set(re.findall(r"--brand-(\d+):", css))
    used = {shade for path in TEMPLATES.glob("*.html") for shade in re.findall(r"brand-(\d+)", path.read_text())}
    assert used <= defined, f"templates use brand shades with no colour: {sorted(used - defined)}"


def test_the_old_green_brand_colour_is_gone_except_where_green_means_success():
    leftovers = [
        path.name for path in TEMPLATES.glob("*.html")
        if "emerald" in path.read_text() and path.name not in SEMANTIC_GREEN_FILES
    ]
    assert leftovers == []


def test_the_manifest_matches_the_brand_colour():
    manifest = (STATIC / "manifest.webmanifest").read_text()
    assert "#7c3aed" in manifest and "#059669" not in manifest


def test_pages_still_render_with_a_goal_and_carry_over_note(logged_in):
    set_goal(logged_in)
    for url in ("/", "/progress", "/goals", "/account"):
        assert logged_in.get(url).status_code == 200
