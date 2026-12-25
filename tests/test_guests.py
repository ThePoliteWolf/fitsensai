"""Guest visits: trying the app without Google. They must expire, clean up after themselves, and never crowd out
or touch real accounts."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import users
from app.models import GUEST_PREFIX, Meal, User
from tests.conftest import sign_in
from tests.helpers import HTMX, item_form

DAY = "2026-01-05"


def start_guest(browser: TestClient) -> TestClient:
    response = browser.post("/auth/guest")
    assert response.status_code == 303 and response.headers["location"] == "/"
    return browser


def counts(app) -> tuple[int, int]:
    """(guests, Google accounts) in the database."""
    with app.state.session_factory() as session:
        return users.count_guests(session), users.count_users(session)


def meal_count(app) -> int:
    with app.state.session_factory() as session:
        return session.scalar(select(func.count()).select_from(Meal))


def age_accounts(app, hours: float, guests_only: bool = True) -> None:
    """Pretend accounts were created `hours` ago."""
    with app.state.session_factory() as session:
        query = select(User).where(User.google_sub.startswith(GUEST_PREFIX)) if guests_only else select(User)
        for user in session.scalars(query):
            user.created_at = datetime.now(UTC) - timedelta(hours=hours)
        session.commit()


def log_meal(browser: TestClient, raw_text: str) -> None:
    assert browser.post("/meals", data=item_form(day=DAY, raw_text=raw_text), headers=HTMX).status_code == 204


def test_the_login_page_offers_a_guest_visit(client):
    page = client.get("/login").text
    assert "Try it as a guest" in page and "deleted after 24 hours" in page


def test_a_guest_gets_straight_in_and_never_sees_a_made_up_email(client, app):
    start_guest(client)
    home = client.get("/")
    account = client.get("/account").text
    assert home.status_code == 200 and 'aria-label="Account: Guest"' in home.text
    assert "Guest visit" in account and "about 24 hours" in account and "End guest visit" in account
    assert users.GUEST_EMAIL_DOMAIN not in home.text + account
    assert counts(app) == (1, 0)


def test_guests_never_see_each_others_meals(app):
    with TestClient(app, follow_redirects=False) as first, TestClient(app, follow_redirects=False) as second:
        start_guest(first)
        start_guest(second)
        log_meal(first, "poha with peanuts")
        assert "poha with peanuts" in first.get(f"/?day={DAY}").text
        assert "poha with peanuts" not in second.get(f"/?day={DAY}").text


def test_an_expired_guest_is_deleted_with_everything_when_they_come_back(client, app):
    start_guest(client)
    log_meal(client, "poha with peanuts")
    age_accounts(app, hours=24.1)

    response = client.get("/")
    assert response.status_code == 303 and response.headers["location"] == "/login"
    assert "guest visit has ended" in client.get("/login").text
    assert counts(app) == (0, 0) and meal_count(app) == 0


def test_a_new_guest_clears_out_expired_ones_but_never_google_accounts(app):
    with TestClient(app, follow_redirects=False) as old_guest, TestClient(app, follow_redirects=False) as person:
        start_guest(old_guest)
        log_meal(sign_in(person, "priya@example.com"), "dal and rice")
        age_accounts(app, hours=100, guests_only=False)  # the Google account is old too, and must survive
        with TestClient(app, follow_redirects=False) as new_guest:
            start_guest(new_guest)
        assert counts(app) == (1, 1)
        assert "dal and rice" in person.get(f"/?day={DAY}").text


def test_guest_places_run_out_and_free_up_when_guests_expire(client, app):
    app.state.settings.max_guests = 1
    with TestClient(app, follow_redirects=False) as first:
        start_guest(first)
    refused = client.post("/auth/guest")
    assert refused.status_code == 503 and "guest places are taken" in refused.text

    age_accounts(app, hours=25)
    start_guest(client)
    assert counts(app) == (1, 0)


def test_guests_dont_use_up_the_places_kept_for_google_accounts(client, app):
    app.state.settings.max_users = 1
    with TestClient(app, follow_redirects=False) as guest:
        start_guest(guest)
    sign_in(client, "priya@example.com")
    assert counts(app) == (1, 1)


def test_invite_only_still_lets_guests_in(client, app):
    app.state.settings.allowed_emails = "friend@gmail.com"
    start_guest(client)
    assert client.get("/").status_code == 200


def test_ending_a_guest_visit_deletes_it_but_logging_out_keeps_a_google_account(app):
    with TestClient(app, follow_redirects=False) as guest, TestClient(app, follow_redirects=False) as person:
        start_guest(guest)
        sign_in(person, "priya@example.com")
        assert guest.post("/logout").status_code == 303
        assert person.post("/logout").status_code == 303
        assert counts(app) == (0, 1)


def test_switching_guests_off_ends_visits_and_removes_the_button(client, app):
    start_guest(client)
    app.state.settings.guest_hours = 0

    assert client.get("/").status_code == 303
    assert counts(app) == (0, 0)
    assert "Try it as a guest" not in client.get("/login").text
    assert client.post("/auth/guest").status_code == 404


def test_another_site_cant_start_a_guest_visit(client, app):
    refused = client.post("/auth/guest", headers={"Origin": "https://evil.example"})
    assert refused.status_code == 403 and counts(app) == (0, 0)
    assert client.post("/auth/guest", headers={"Origin": "http://testserver"}).status_code == 303


def test_guest_and_google_ids_cant_clash():
    assert not users.GUEST_EMAIL_DOMAIN.endswith(".com") and users.GUEST_EMAIL_DOMAIN.endswith(".invalid")
    assert not GUEST_PREFIX[0].isdigit()  # Google's ids (the `sub`) are all digits
