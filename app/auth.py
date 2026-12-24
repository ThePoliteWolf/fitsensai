import secrets

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app import users
from app.config import Settings
from app.deps import get_db, get_google, get_settings
from app.google_auth import GoogleClient, GoogleProfile, LoginError
from app.templating import templates

SESSION_MAX_AGE = 60 * 60 * 24 * 30

router = APIRouter()
dev_router = APIRouter()  # only mounted when settings.dev_login_enabled (never in production)


def _login_page(request: Request, settings: Settings, error: str | None = None, status: int = 200):
    notice = request.session.pop("notice", None)
    context = {"error": error, "notice": notice, "google": settings.google_configured, "dev": settings.dev_login_enabled}
    return templates.TemplateResponse(request, "login.html", context, status_code=status)


def _start_session(request: Request, user_id: int) -> RedirectResponse:
    request.session.clear()  # never reuse a pre-login session (prevents session fixation)
    request.session["user_id"] = user_id
    return RedirectResponse("/", status_code=303)


def _redirect_uri(request: Request, settings: Settings) -> str:
    base = settings.public_url.rstrip("/") or str(request.base_url).rstrip("/")
    return f"{base}/auth/google/callback"


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, settings: Settings = Depends(get_settings)):
    if isinstance(request.session.get("user_id"), int):
        return RedirectResponse("/", status_code=303)  # already signed in (or "/" will clear a stale cookie)
    return _login_page(request, settings)


@router.get("/auth/google")
def google_start(request: Request, settings: Settings = Depends(get_settings), google: GoogleClient | None = Depends(get_google)):
    if google is None:
        return _login_page(request, settings, "Google sign-in isn't set up on this server.", status=404)
    state = secrets.token_urlsafe(32)
    request.session["oauth_state"] = state  # proves the callback belongs to a sign-in WE started
    return RedirectResponse(google.authorization_url(_redirect_uri(request, settings), state), status_code=302)


@router.get("/auth/google/callback")
def google_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    google: GoogleClient | None = Depends(get_google),
):
    expected = request.session.pop("oauth_state", "")
    if error:
        return _login_page(request, settings, "Sign-in was cancelled.", status=400)
    if google is None or not code or not expected or not secrets.compare_digest(state, expected):
        return _login_page(request, settings, "That sign-in link expired. Please try again.", status=400)
    try:
        profile = google.fetch_profile(code, _redirect_uri(request, settings))
        user = users.sign_in(session, settings, profile)
    except (LoginError, users.SignInDenied) as exc:
        return _login_page(request, settings, str(exc), status=403 if isinstance(exc, users.SignInDenied) else 502)
    return _start_session(request, user.id)


@dev_router.post("/dev/login")
def dev_login(
    request: Request,
    email: str = Form(""),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Local-development stand-in for Google. Pretends `email` was verified by Google."""
    email = email.strip().lower()
    if "@" not in email:
        return _login_page(request, settings, "Enter an email address.", status=400)
    profile = GoogleProfile(sub=f"dev:{email}", email=email, email_verified=True, name=email.split("@")[0])
    try:
        user = users.sign_in(session, settings, profile)
    except users.SignInDenied as exc:
        return _login_page(request, settings, str(exc), status=403)
    return _start_session(request, user.id)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
