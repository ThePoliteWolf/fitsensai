import secrets

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app import users
from app.config import Settings
from app.deps import get_db, get_google, get_settings, session_user
from app.exercises import MOTIONS
from app.google_auth import GoogleClient, GoogleProfile, LoginError
from app.languages import SAMPLE_MEALS
from app.templating import templates

SESSION_MAX_AGE = 60 * 60 * 24 * 30

router = APIRouter()
dev_router = APIRouter()  # only mounted when settings.dev_login_enabled (never in production)


def landing_page(request: Request, settings: Settings, error: str | None = None, status: int = 200):
    """The public tour and sign-in share one page, including after an authentication error."""
    notice = request.session.pop("notice", None)
    context = {
        "motions": MOTIONS, "sample_meals": SAMPLE_MEALS,
        "error": error, "notice": notice, "google": settings.google_configured, "dev": settings.dev_login_enabled,
        "live_sign_in": settings.dev_login_enabled and settings.preview_live_google,
        "guest_hours": settings.guest_hours if settings.guests_enabled else None,
    }
    return templates.TemplateResponse(
        request, "landing.html", context, status_code=status,
        headers={"Cache-Control": "private, no-store", "Vary": "Cookie"},
    )


def _start_session(request: Request, user_id: int, *, voice: bool = False, welcome: bool = False) -> RedirectResponse:
    request.session.clear()  # never reuse a pre-login session (prevents session fixation)
    request.session["user_id"] = user_id
    if welcome:
        request.session["welcome"] = True
    return RedirectResponse("/#meal-field" if voice else "/", status_code=303)


def _site(request: Request, settings: Settings) -> str:
    """Our public address, like https://my-app.onrender.com (no trailing slash)."""
    return settings.public_url.rstrip("/") or str(request.base_url).rstrip("/")


def _redirect_uri(request: Request, settings: Settings) -> str:
    return f"{_site(request, settings)}/auth/google/callback"


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, settings: Settings = Depends(get_settings)):
    if isinstance(request.session.get("user_id"), int):
        return RedirectResponse("/", status_code=303)  # already signed in (or "/" will clear a stale cookie)
    return landing_page(request, settings)


@router.get("/auth/google")
def google_start(request: Request, settings: Settings = Depends(get_settings), google: GoogleClient | None = Depends(get_google)):
    if google is None:
        return landing_page(request, settings, "Google sign-in isn't set up on this server.", status=404)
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
        return landing_page(request, settings, "Sign-in was cancelled.", status=400)
    if google is None or not code or not expected or not secrets.compare_digest(state, expected):
        return landing_page(request, settings, "That sign-in link expired. Please try again.", status=400)
    try:
        profile = google.fetch_profile(code, _redirect_uri(request, settings))
        user = users.sign_in(session, settings, profile)
    except (LoginError, users.SignInDenied) as exc:
        return landing_page(request, settings, str(exc), status=403 if isinstance(exc, users.SignInDenied) else 502)
    response = _start_session(request, user.id, welcome=user.first_sign_in)
    request.session["google_sub"] = user.google_sub
    return response


@router.post("/auth/guest")
def guest_start(request: Request, session: Session = Depends(get_db), settings: Settings = Depends(get_settings),
                voice: bool = False):
    if not settings.guests_enabled:
        return landing_page(request, settings, "Guest visits are switched off on this server.", status=404)
    # Browsers say which site a form came from. Refusing other sites stops a page elsewhere from quietly
    # swapping a visitor's own account for a guest one.
    origin = request.headers.get("origin")
    if origin is not None and origin != _site(request, settings):
        return landing_page(request, settings, "That request didn't come from this site. Please try again.", status=403)
    # A visitor may already have signed in from another tab since opening the tour.
    if "user_id" in request.session:
        return RedirectResponse("/#meal-field" if voice else "/", status_code=303)
    try:
        user = users.start_guest(session, settings)
    except users.SignInDenied as exc:
        return landing_page(request, settings, str(exc), status=503)
    return _start_session(request, user.id, voice=voice)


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
        return landing_page(request, settings, "Enter an email address.", status=400)
    profile = GoogleProfile(sub=f"dev:{email}", email=email, email_verified=True, name=email.split("@")[0])
    try:
        user = users.sign_in(session, settings, profile)
    except users.SignInDenied as exc:
        return landing_page(request, settings, str(exc), status=403)
    return _start_session(request, user.id, welcome=user.first_sign_in)


@router.post("/logout")
def logout(request: Request, session: Session = Depends(get_db)):
    user = session_user(request, session)
    if user is not None and user.is_guest:
        users.delete_account(session, user)  # nobody can ever sign back in to a guest account
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
