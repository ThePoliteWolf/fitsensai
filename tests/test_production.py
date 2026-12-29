"""Things that only matter once the app is on the public internet, and the account page."""

import pytest

from app.config import Settings
from app.main import create_app
from tests.helpers import fake_llm, item_form, HTMX

STRONG = {
    "session_secret": "s" * 40,
    "google_client_id": "1234567890-abcdef.apps.googleusercontent.com",
    "google_client_secret": "GOCSPX-abcdefghijklmnop",
    "public_url": "https://my-app.onrender.com",
}


def public_settings(tmp_path, **overrides) -> Settings:
    values = {"cookie_secure": True, "database_url": f"sqlite:///{tmp_path / 'p.db'}", **STRONG, **overrides}
    return Settings(_env_file=None, **values)


NEON_URL = "postgresql://user:pw@ep-example.neon.tech/neondb?sslmode=require"


def problems_for(**overrides) -> list[str]:
    values = {"database_url": NEON_URL, **STRONG, **overrides}
    return Settings(_env_file=None, **values).production_problems()


# --- refuse to start misconfigured on the internet ---

@pytest.mark.parametrize("override", [
    {"session_secret": "change-me-too"},
    {"session_secret": "too-short"},
    {"google_client_id": ""},
    {"google_client_secret": ""},
    {"public_url": ""},
    {"public_url": "http://my-app.onrender.com"},  # must be https
])
def test_public_deploy_refuses_a_bad_config(tmp_path, override):
    with pytest.raises(RuntimeError, match="Refusing to start"):
        create_app(public_settings(tmp_path, **override), ask_llm=fake_llm)


def test_public_deploy_refuses_to_fall_back_to_the_local_sqlite_file(tmp_path):
    # The mistake this catches: DATABASE_URL missing in Render, so data would go to a disk that is wiped each deploy.
    settings = Settings(_env_file=None, cookie_secure=True, **STRONG)
    assert settings.database_url == "sqlite:///./fitsensai.db"
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        create_app(settings, ask_llm=fake_llm)


def test_public_deploy_starts_with_everything_set(tmp_path):
    create_app(public_settings(tmp_path), ask_llm=fake_llm)


def test_local_dev_needs_no_google_credentials(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'd.db'}")
    create_app(settings, ask_llm=fake_llm)  # cookie_secure is False: no complaint


# --- error messages say what's wrong, never echo secrets ---

def test_each_problem_is_named():
    problems = problems_for(google_client_id="", google_client_secret="", public_url="")
    assert any("GOOGLE_CLIENT_ID is not set" in p for p in problems)
    assert any("GOOGLE_CLIENT_SECRET is not set" in p for p in problems)
    assert any("PUBLIC_URL" in p for p in problems)


@pytest.mark.parametrize("name", ["google_client_id", "google_client_secret", "session_secret"])
def test_stray_whitespace_in_a_pasted_secret_is_caught(name):
    (problem,) = problems_for(**{name: STRONG[name] + "\n"})
    assert "space or newline" in problem


def test_error_messages_never_contain_the_secret():
    short = "abc"  # too short, so a problem IS reported
    (problem,) = problems_for(google_client_secret=short)
    assert short not in problem and str(len(short)) not in problem


def test_good_settings_report_no_problems():
    assert problems_for() == []


# --- health check ---

def test_healthz_needs_no_login(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# --- account page ---

def test_account_page_shows_who_is_signed_in(logged_in):
    html = logged_in.get("/account").text
    assert "me@example.com" in html
    assert "Delete my account" in html


def test_deleting_needs_the_confirmation_word(logged_in):
    logged_in.post("/meals", data=item_form(day="2026-01-05", raw_text="keep me"), headers=HTMX)
    response = logged_in.post("/account/delete", data={"confirm": "yes please"})
    assert response.status_code == 400
    assert "Type DELETE" in response.text
    assert "keep me" in logged_in.get("/?day=2026-01-05").text  # nothing was deleted


def test_deleting_works_and_says_so_on_the_login_page(logged_in):
    logged_in.post("/meals", data=item_form(day="2026-01-05"), headers=HTMX)
    response = logged_in.post("/account/delete", data={"confirm": "delete"})  # case-insensitive
    assert response.status_code == 303 and response.headers["location"] == "/login"
    assert "were deleted" in logged_in.get("/login").text
    assert logged_in.get("/?day=2026-01-05").status_code == 303
