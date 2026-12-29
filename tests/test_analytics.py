from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app import analytics, users
from app.config import Settings
from app.google_auth import GoogleProfile
from app.models import ActiveDay, User
from tests.test_auth import FakeGoogle, finish_sign_in, make_client, start_sign_in


def google_login(client):
    assert finish_sign_in(client, start_sign_in(client)).status_code == 303


def test_only_configured_google_account_can_view_counts(tmp_path):
    google = FakeGoogle()
    with make_client(tmp_path, google, analytics_admin_email="  PRIYA@gmail.com ") as client:
        assert client.get("/admin").headers["location"] == "/login"
        client.post("/auth/guest")
        assert client.get("/admin").status_code == 403
        assert 'href="/admin"' not in client.get("/account").text
        client.post("/logout")
        google_login(client)
        assert 'href="/admin"' in client.get("/account").text
        response = client.get("/admin")
        assert response.status_code == 200
        assert "private, no-store" == response.headers["cache-control"]
        assert "Daily active users" in response.text
        client.post("/logout")
        google.profile = GoogleProfile("sub-2", "someone@example.com", True, "Another person")
        google_login(client)
        assert client.get("/admin").status_code == 403
        assert 'href="/admin"' not in client.get("/account").text
        client.app.state.settings.analytics_admin_email = google.profile.email
        assert "priya@gmail.com" not in client.get("/admin").text.lower()


def test_stale_session_cannot_access_dashboard_after_account_id_reuse(tmp_path):
    with make_client(tmp_path, FakeGoogle(), analytics_admin_email="priya@gmail.com") as client:
        google_login(client)
        with client.app.state.session_factory() as db:
            user = db.scalar(select(User))
            user.google_sub = "different-google-identity"
            db.commit()
        assert client.get("/admin").status_code == 403
        assert 'href="/admin"' not in client.get("/account").text


def test_no_admin_by_default_even_for_legacy_owner(tmp_path):
    with make_client(tmp_path, FakeGoogle(), admin_email="priya@gmail.com") as client:
        google_login(client)
        assert 'href="/admin"' not in client.get("/account").text
        assert client.get("/admin").status_code == 403
        with client.app.state.session_factory() as db:
            assert db.scalar(select(ActiveDay)) is None


def test_local_email_login_cannot_grant_admin_access(logged_in, settings):
    settings.analytics_admin_email = "me@example.com"
    assert logged_in.get("/admin").status_code == 403
    assert 'href="/admin"' not in logged_in.get("/account").text


def test_visits_count_once_per_local_day_across_sessions(tmp_path, monkeypatch):
    with make_client(tmp_path, FakeGoogle(), analytics_admin_email="priya@gmail.com") as client:
        settings = client.app.state.settings
        clock = datetime(2026, 12, 29, 18, 29, tzinfo=UTC)
        monkeypatch.setattr(Settings, "now", lambda self: clock.astimezone(ZoneInfo(self.timezone)))
        client.post("/auth/guest")
        client.get("/")
        client.post("/logout")
        google_login(client)
        client.get("/healthz")
        client.get("/admin")
        with client.app.state.session_factory() as db:
            assert db.scalar(select(ActiveDay)) is None
            assert analytics.dashboard(db, settings)["series"][-1][1] is None
        assert client.get("/").status_code == 200
        client.get("/account")
        client.post("/logout")
        google_login(client)
        client.get("/")
        with client.app.state.session_factory() as db:
            assert list(db.scalars(select(ActiveDay.day))) == [settings.today()]
            user = db.scalar(select(User))
            db.add(ActiveDay(user_id=user.id, day=settings.today() - timedelta(days=29)))
            db.commit()
        clock += timedelta(minutes=1)
        client.get("/account")
        with client.app.state.session_factory() as db:
            stats = analytics.dashboard(db, settings)
            assert stats["daily"] == stats["weekly"] == stats["monthly"] == 1
            assert [count for _, count in stats["series"]] == [None] * 5 + [1, 1]
            assert len(db.scalars(select(ActiveDay)).all()) == 2
            users.delete_account(db, db.scalar(select(User)))
            assert db.scalar(select(ActiveDay)) is None


def test_registration_boundary_guests_and_distinct_windows(session, settings, monkeypatch):
    now = datetime(2026, 12, 30, 8, tzinfo=ZoneInfo(settings.timezone))
    monkeypatch.setattr(Settings, "now", lambda self: now)
    midnight = now.replace(hour=0).astimezone(UTC)
    for i, sub in enumerate(["a", "b", "c", "d", "guest:x", "guest:y", "dev:z"]):
        created = midnight - timedelta(seconds=i)
        if sub == "guest:y":
            created = now.astimezone(UTC) - timedelta(hours=settings.guest_hours)
        session.add(User(id=i+1, google_sub=sub, email=f"{i}@example.com", created_at=created))
    session.flush()
    for uid, ago in [(1, 0), (1, 6), (2, 6), (3, 7), (4, 29), (2, 30)]:
        session.add(ActiveDay(user_id=uid, day=now.date() - timedelta(days=ago)))
    session.commit()
    stats = analytics.dashboard(session, settings)
    assert stats["total"] == 4
    assert stats["new"] == stats["guests"] == 1
    assert (stats["daily"], stats["weekly"], stats["monthly"]) == (1, 2, 4)
    assert [n for _, n in stats["series"]] == [2, 0, 0, 0, 0, 0, 1]
