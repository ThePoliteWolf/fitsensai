"""Small FastAPI dependencies. Everything comes from `app.state`, set up in main.py."""

from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app import users
from app.config import Settings
from app.google_auth import GoogleClient
from app.models import User
from app.parser import AskLLM
from app.ratelimit import RateLimiter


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


def current_user(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """The signed-in person, or a redirect to the login page.

    Checked on every request, not just at login: if the guest list is switched on later,
    people who aren't on it are locked out straight away, and deleted accounts stop working.
    """
    user_id = request.session.get("user_id")
    user = users.get_user(session, user_id) if isinstance(user_id, int) else None
    if user is not None and users.is_allowed(settings, user.email):
        return user
    request.session.clear()
    # htmx follows redirects silently and would paste the login page into a
    # fragment, so tell it to do a full-page redirect instead.
    if request.headers.get("HX-Request"):
        raise HTTPException(401, headers={"HX-Redirect": "/login"})
    raise HTTPException(303, headers={"Location": "/login"})
