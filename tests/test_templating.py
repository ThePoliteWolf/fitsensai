from datetime import UTC, datetime

from app.templating import clock, kcal, num, percent


def test_kcal_adds_thousands_separators_and_rounds():
    assert kcal(1234.6) == "1,235"
    assert kcal(0) == "0"


def test_clock_converts_naive_utc_to_the_users_timezone():
    naive_utc = datetime(2026, 1, 5, 3, 12)  # what SQLite returns
    assert clock(naive_utc, "Asia/Kolkata") == "8:42 am"


def test_clock_handles_aware_datetimes_and_afternoons():
    aware = datetime(2026, 1, 5, 9, 5, tzinfo=UTC)
    assert clock(aware, "Asia/Kolkata") == "2:35 pm"


def test_num_never_eats_real_zeros():
    assert num(120, 0) == "120"
    assert num(100, 0) == "100"
    assert num(0, 0) == "0"


def test_num_trims_decimal_zeros_only():
    assert num(12.0) == "12"
    assert num(12.345) == "12.3"
    assert num(2.5, 2) == "2.5"
    assert num(10.0, 2) == "10"


def test_percent_is_capped_and_safe_without_a_target():
    assert percent(50, 200) == 25
    assert percent(500, 200) == 100
    assert percent(50, 0) == 0


# --- static files must never be served from a stale browser cache ---

def test_asset_urls_change_when_the_file_changes(tmp_path, monkeypatch):
    import os

    import app.templating as templating

    (tmp_path / "static").mkdir()
    css = tmp_path / "static" / "app.css"
    css.write_text(":root { --brand-500: 1 2 3; }")
    monkeypatch.setattr(templating, "BASE_DIR", tmp_path)

    before = templating.asset("app.css")
    os.utime(css, ns=(css.stat().st_atime_ns, css.stat().st_mtime_ns + 5_000_000_000))  # "a new deploy touched it"

    assert before.startswith("/static/app.css?v=")
    assert templating.asset("app.css") != before  # new URL, so a browser can't reuse the old cached copy
    assert templating.asset("app.css") == templating.asset("app.css")  # and stable while the file is unchanged


def test_pages_load_the_stylesheet_and_scripts_through_versioned_urls(logged_in):
    import re

    html = logged_in.get("/").text
    for name in ("app.css", "app.js", "theme.js"):
        assert re.search(rf'(href|src)="/static/{re.escape(name)}\?v=\d+"', html), f"{name} isn't versioned"


def test_the_versioned_url_still_serves_the_file(logged_in):
    import re

    url = re.search(r'href="(/static/app\.css\?v=\d+)"', logged_in.get("/").text).group(1)
    response = logged_in.get(url)
    assert response.status_code == 200 and "--brand-500" in response.text
