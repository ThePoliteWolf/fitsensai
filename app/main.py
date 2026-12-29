import logging

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError
from starlette.middleware.sessions import SessionMiddleware

from app import account, activity_web, auth, coach_web, models, progress_web, recap_web, talk_back_web, users, web  # noqa: F401
from app import workout_web
from app.config import Settings, get_settings
from app.db import Base, add_missing_columns, make_engine, make_session_factory
from app.google_auth import GoogleClient
from app.keepalive import keep_awake_lifespan
from app.llm import make_meal_asker
from app.parser import AskLLM
from app.ratelimit import RateLimiter
from app.security_headers import SecurityHeaders
from app.talk_back import Replies
from app.templating import BASE_DIR

logger = logging.getLogger("uvicorn.error")  # shows up in Render's log


def describe_database(engine: Engine) -> str:
    """Which database we're on, without the password."""
    url = engine.url
    return f"{url.get_backend_name()} {url.host or 'local file'}/{url.database}"


def create_app(
    settings: Settings | None = None,
    ask_llm: AskLLM | None = None,
    google: GoogleClient | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    # COOKIE_SECURE=true means "we're on the internet over https": refuse weak or missing secrets there.
    if settings.cookie_secure and (problems := settings.production_problems()):
        raise RuntimeError("Refusing to start: " + "; ".join(problems))
    engine = make_engine(settings.database_url)
    try:
        Base.metadata.create_all(engine)
        add_missing_columns(engine)
    except OperationalError as exc:
        raise RuntimeError(
            "Can't connect to the database. Check DATABASE_URL. "
            "(Some work/school networks and VPNs block Postgres on port 5432; use SQLite locally.)"
        ) from exc

    keep_awake_url = settings.keep_awake_url
    lifespan = keep_awake_lifespan(keep_awake_url, settings.keep_awake_minutes * 60) if keep_awake_url else None
    app = FastAPI(title="FitSensAI", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.state.session_factory = make_session_factory(engine)
    with app.state.session_factory() as session:
        expired = users.purge_expired_guests(session, settings)
        logger.info(
            "Database: %s | accounts: %d | guests: %d (%d expired ones deleted) | old meals waiting to be claimed: %d",
            describe_database(engine), users.count_users(session), users.count_guests(session), expired,
            users.count_unclaimed_meals(session),
        )
    app.state.ask_llm = ask_llm or make_meal_asker(settings)
    app.state.google = google or (
        GoogleClient(settings.google_client_id, settings.google_client_secret) if settings.google_configured else None
    )
    app.state.ai_limiter = RateLimiter(settings.ai_lookups_per_hour, total_limit=settings.ai_lookups_per_hour_total)
    app.state.talk_back = Replies(settings.max_users + settings.max_guests)  # one reply each for everyone who can exist

    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        max_age=auth.SESSION_MAX_AGE,
        same_site="lax",
        https_only=settings.cookie_secure,
    )
    app.add_middleware(SecurityHeaders, https=settings.cookie_secure)
    app.include_router(auth.router)
    if settings.dev_login_enabled:  # the route doesn't even exist in a real deployment
        app.include_router(auth.dev_router)
    app.include_router(account.router)
    app.include_router(coach_web.router)
    app.include_router(web.home_router)
    app.include_router(web.router)
    app.include_router(progress_web.router)
    app.include_router(recap_web.router)
    app.include_router(activity_web.router)
    app.include_router(workout_web.router)
    app.include_router(talk_back_web.router)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        # Deliberately skips the database: uptime pings must not keep Neon awake (it bills compute time).
        return {"status": "ok"}

    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
    return app


def app_factory() -> FastAPI:
    """Entry point for uvicorn: `uvicorn app.main:app_factory --factory`."""
    return create_app()
