"""Sign-in flow with a fake Google (no network). Covers the security-sensitive paths."""

from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import Settings
from app.google_auth import GoogleProfile, LoginError
from app.main import create_app
from tests.helpers import fake_llm

PUBLIC_URL = "https://app.example.com"


class FakeGoogle:
    def __init__(self, profile: GoogleProfile | None = None, error: str | None = None):
        self.profile = profile or GoogleProfile("sub-1", "Priya@Gmail.com", True, "Priya")
        self.error = error
        self.exchanged: list[tuple[str, str]] = []

    def authorization_url(self, redirect_uri: str, state: str) -> str:
        return f"https://accounts.google.test/auth?state={state}&redirect_uri={redirect_uri}"

    def fetch_profile(self, code: str, redirect_uri: str) -> GoogleProfile:
        if self.error:
            raise LoginError(self.error)
        self.exchanged.append((code, redirect_uri))
        return self.profile


def make_client(tmp_path, google: FakeGoogle, **overrides) -> TestClient:
    settings = Settings(
        _env_file=None,
        session_secret="test-secret",
        database_url=f"sqlite:///{tmp_path / 'auth.db'}",
        google_client_id="client-id-1234567890abcdef",
        google_client_secret="client-secret-123",
        public_url=PUBLIC_URL,
        **overrides,
    )
    return TestClient(create_app(settings, ask_llm=fake_llm, google=google), follow_redirects=False)


def start_sign_in(client: TestClient) -> str:
    """Press 'Sign in with Google'; returns the state our server sent to Google."""
    response = client.get("/auth/google")
    assert response.status_code == 302
    return parse_qs(urlparse(response.headers["location"]).query)["state"][0]


def finish_sign_in(client: TestClient, state: str, code: str = "the-code"):
    return client.get("/auth/google/callback", params={"code": code, "state": state})


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def web(tmp_path, google):
    with make_client(tmp_path, google) as client:
        yield client


# --- the happy path ---

def test_sign_in_is_part_of_the_public_tour(web):
    for path in ("/", "/login"):
        html = web.get(path).text
        assert 'data-page="landing"' in html
        hero = html.split('<section class="hero"', 1)[1].split("</section>", 1)[0]
        assert 'href="/auth/google"' in hero and "Sign in with Google" in hero
        assert hero.index("/auth/google") < hero.index('action="/auth/guest"')
        assert "Try as a guest" in hero and "Try voice logging" not in hero
        assert "/dev/login" not in html


def test_full_sign_in_creates_the_account_and_logs_in(web, google):
    state = start_sign_in(web)
    response = finish_sign_in(web, state)
    assert response.status_code == 303 and response.headers["location"] == "/"
    home = web.get("/")
    assert home.status_code == 200
    assert "priya@gmail.com" in home.text.lower()  # avatar label carries the (lowercased) email
    assert 'id="welcome"' in home.text and "<bdi>Priya</bdi>" in home.text
    web.post("/logout")
    finish_sign_in(web, start_sign_in(web))
    assert 'id="welcome"' not in web.get("/").text


def test_google_is_sent_the_public_https_callback_not_a_guessed_one(web, google):
    finish_sign_in(web, start_sign_in(web), code="abc")
    assert google.exchanged == [("abc", f"{PUBLIC_URL}/auth/google/callback")]


def test_signing_in_again_reuses_the_same_account(tmp_path, google):
    with make_client(tmp_path, google) as web:
        finish_sign_in(web, start_sign_in(web))
        web.post("/logout")
        finish_sign_in(web, start_sign_in(web))
        assert web.get("/account").text.count("priya@gmail.com") >= 1
        assert web.app.state.session_factory().execute(text("select count(*) from users")).scalar() == 1


# --- forged or broken callbacks ---

def test_callback_with_the_wrong_state_is_rejected(web):
    start_sign_in(web)
    response = finish_sign_in(web, state="forged-state")
    assert response.status_code == 400
    assert web.get("/account").status_code == 303  # still logged out


def test_callback_without_starting_sign_in_is_rejected(web):
    assert finish_sign_in(web, state="whatever").status_code == 400
    assert web.get("/account").status_code == 303


def test_state_can_only_be_used_once(web):
    state = start_sign_in(web)
    assert finish_sign_in(web, state).status_code == 303
    web.post("/logout")
    assert finish_sign_in(web, state).status_code == 400  # replaying the same callback fails


def test_each_sign_in_attempt_gets_a_fresh_state(web):
    assert start_sign_in(web) != start_sign_in(web)


def test_user_cancelling_on_googles_screen_is_handled(web):
    start_sign_in(web)
    response = web.get("/auth/google/callback", params={"error": "access_denied"})
    assert response.status_code == 400
    assert "cancelled" in response.text


def test_google_being_down_shows_a_message(tmp_path):
    with make_client(tmp_path, FakeGoogle(error="Couldn't reach Google. Check your connection and try again.")) as web:
        response = finish_sign_in(web, start_sign_in(web))
        assert response.status_code == 502
        assert "Couldn&#39;t reach Google" in response.text


def test_unverified_google_email_is_refused(tmp_path):
    profile = GoogleProfile("sub-x", "fake@example.com", False, "Fake")
    with make_client(tmp_path, FakeGoogle(profile)) as web:
        response = finish_sign_in(web, start_sign_in(web))
        assert response.status_code == 403
        assert web.get("/account").status_code == 303


# --- invite list and capacity ---

def test_open_signup_lets_any_google_user_join(web):
    assert finish_sign_in(web, start_sign_in(web)).status_code == 303


def test_invite_only_blocks_people_not_on_the_list(tmp_path, google):
    with make_client(tmp_path, google, allowed_emails="friend@gmail.com") as web:
        response = finish_sign_in(web, start_sign_in(web))
        assert response.status_code == 403
        assert "invite-only" in response.text
        assert web.get("/account").status_code == 303


def test_invite_only_matching_ignores_case_and_spaces(tmp_path, google):
    with make_client(tmp_path, google, allowed_emails=" other@x.com , PRIYA@gmail.COM ") as web:
        assert finish_sign_in(web, start_sign_in(web)).status_code == 303


def test_turning_on_invite_only_later_locks_out_existing_sessions(tmp_path, google):
    with make_client(tmp_path, google) as web:
        finish_sign_in(web, start_sign_in(web))
        assert web.get("/").status_code == 200
        web.app.state.settings.allowed_emails = "someone-else@gmail.com"
        assert web.get("/").status_code == 303


def test_signups_stop_when_the_app_is_full_but_existing_users_still_get_in(tmp_path):
    first = FakeGoogle(GoogleProfile("s1", "one@gmail.com", True, "One"))
    with make_client(tmp_path, first, max_users=1) as web:
        finish_sign_in(web, start_sign_in(web))
        web.post("/logout")

        web.app.state.google = FakeGoogle(GoogleProfile("s2", "two@gmail.com", True, "Two"))
        denied = finish_sign_in(web, start_sign_in(web))
        assert denied.status_code == 403 and "full" in denied.text

        web.app.state.google = first
        assert finish_sign_in(web, start_sign_in(web)).status_code == 303


# --- logout and stale sessions ---

def test_logout_ends_the_session(web):
    finish_sign_in(web, start_sign_in(web))
    web.post("/logout")
    assert web.get("/account").status_code == 303


def test_a_cookie_for_a_deleted_user_does_not_work(web):
    finish_sign_in(web, start_sign_in(web))
    web.post("/account/delete", data={"confirm": "DELETE"})
    assert web.get("/account").status_code == 303


# --- the dev login must never exist where it shouldn't ---

def test_dev_login_exists_in_plain_local_mode(client):
    html = client.get("/login").text
    assert "/dev/login" in html and "Local email sign-in" in html
    assert "https://fitsensai.onrender.com/auth/google" not in html
    assert client.post("/dev/login", data={"email": "dev@example.com"}).status_code == 303


def test_preview_can_link_to_hosted_google_without_moving_guest_sessions(client):
    client.app.state.settings.preview_live_google = True
    html = client.get("/").text
    assert 'href="https://fitsensai.onrender.com/auth/google"' in html
    assert "Sign in with Google" in html and "opens the live FitSensAI app" in html
    assert 'action="/auth/guest"' in html
    assert client.post("/auth/guest").headers["location"] == "/"


def test_configured_google_uses_its_own_callback_even_with_preview_flag(web):
    web.app.state.settings.preview_live_google = True
    html = web.get("/").text
    assert 'href="/auth/google"' in html
    assert "https://fitsensai.onrender.com/auth/google" not in html
    assert "/dev/login" not in html


def test_dev_login_route_is_absent_once_google_is_configured(web):
    assert web.post("/dev/login", data={"email": "hacker@example.com"}).status_code == 404


def test_dev_login_route_is_absent_on_a_secure_deployment(tmp_path):
    settings = Settings(
        _env_file=None, cookie_secure=True, session_secret="s" * 40, public_url=PUBLIC_URL,
        database_url=f"sqlite:///{tmp_path / 'p.db'}",
        google_client_id="client-id-1234567890abcdef", google_client_secret="client-secret-123",
    )
    with TestClient(create_app(settings, ask_llm=fake_llm, google=FakeGoogle()), follow_redirects=False) as web:
        assert web.post("/dev/login", data={"email": "hacker@example.com"}).status_code == 404


def test_google_start_without_credentials_explains_itself(client):
    assert client.get("/auth/google").status_code == 404
