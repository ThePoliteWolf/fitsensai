"""Small FastAPI dependencies. Everything comes from `app.state`, set up in main.py."""

from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app import analytics, users
from app.config import Settings
from app.google_auth import GoogleClient
from app.models import User
from app.parser import AskLLM
from app.ratelimit import RateLimiter
from app.talk_back import Replies


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


def get_ask_llm(request: Request) -> AskLLM:
    return request.app.state.ask_llm


def get_google(request: Request) -> GoogleClient | None:
    return request.app.state.google


def get_ai_limiter(request: Request) -> RateLimiter:
    return request.app.state.ai_limiter


def get_talk_back(request: Request) -> Replies:
    """Each person's latest spoken reply. See talk_back."""
    return request.app.state.talk_back


def session_user(request: Request, session: Session) -> User | None:
    """Whoever this browser's session cookie names, without any checks. Use `current_user` to protect a page."""
    user_id = request.session.get("user_id")
    return users.get_user(session, user_id) if isinstance(user_id, int) else None


def current_user(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """The signed-in person, or a redirect to the login page.

    Checked on every request, not just at login: if the invite list (ALLOWED_EMAILS) is switched on later,
    people who aren't on it are locked out straight away, deleted accounts stop working,
    and a guest whose time is up is deleted the moment they come back.
    """
    user = session_user(request, session)
    notice = None
    if user is not None and users.is_expired_guest(settings, user):
        users.delete_account(session, user)
        user, notice = None, "Your guest visit has ended, and everything in it was deleted."
    if user is not None and (user.is_guest or users.is_allowed(settings, user.email)):
        if request.url.path != "/admin":
            analytics.record_visit(request, session, settings, user)
        return user
    request.session.clear()
    if notice:
        request.session["notice"] = notice
    # htmx follows redirects silently and would paste the login page into a
    # fragment, so tell it to do a full-page redirect instead.
    if request.headers.get("HX-Request"):
        raise HTTPException(401, headers={"HX-Redirect": "/login"})
    raise HTTPException(303, headers={"Location": "/login"})
