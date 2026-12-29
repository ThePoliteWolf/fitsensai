"""All settings come from environment variables (or a local .env file)."""

from datetime import date, datetime
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict

# Before accounts existed, every row was stored under this owner. See users.adopt_legacy_data.
LEGACY_OWNER = "me"

DEFAULT_SECRETS = {"change-me", "change-me-too", ""}
MIN_SECRET_LENGTH = 32
MIN_GOOGLE_ID_LENGTH = 20
MIN_GOOGLE_SECRET_LENGTH = 10
DEFAULT_DATABASE_URL = "sqlite:///./fitsensai.db"


def _secret_problem(name: str, value: str, minimum: int) -> str | None:
    if value in DEFAULT_SECRETS:
        return f"{name} is not set (it is empty or still the placeholder)"
    if value != value.strip():
        return f"{name} has a space or newline at the start or end (re-paste it without one)"
    if len(value) < minimum:
        return f"{name} is too short (it needs at least {minimum} characters)"
    return None


def normalize_email(email: str) -> str:
    return email.strip().lower()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    session_secret: str = "change-me-too"
    llm_provider: Literal["gemini", "sarvam"] = "gemini"
    sarvam_api_key: str = ""
    sarvam_model: str = "sarvam-105b"
    sarvam_stt_model: str = "saaras:v4"
    gemini_api_key: str = ""
    # "-latest" alias: Google retires pinned model names (gemini-2.5-flash 404s for new keys).
    gemini_model: str = "gemini-flash-lite-latest"
    database_url: str = DEFAULT_DATABASE_URL
    timezone: str = "Asia/Kolkata"
    # Set to true once deployed behind https so the cookie is never sent over http.
    cookie_secure: bool = False

    # Google sign-in (https://console.cloud.google.com/apis/credentials)
    google_client_id: str = ""
    google_client_secret: str = ""
    # Opt-in for local previews without OAuth credentials. Sign-in stays on the hosted site.
    preview_live_google: bool = False
    # Your site's public https address, e.g. https://my-app.onrender.com. Google redirects back here.
    public_url: str = ""

    # The Google account that inherits the pre-accounts data (meals saved before sign-in existed).
    admin_email: str = ""
    # Single verified Google account allowed to see aggregate usage. Blank disables tracking and access.
    analytics_admin_email: str = ""
    # Comma-separated emails. Empty = anyone with a Google account may join. Set = invite-only.
    allowed_emails: str = ""
    max_users: int = 20
    # "Try it as a guest": an account without Google, deleted with everything in it after this many hours, so
    # hackathon judges can try the app without signing in. Guests aren't affected by ALLOWED_EMAILS or MAX_USERS.
    # 0 = no guests.
    guest_hours: int = 24
    # Guests that may exist at once, so a flood of them can't fill the database.
    max_guests: int = 50
    # AI food lookups per person per hour. Protects the shared provider quota.
    ai_lookups_per_hour: int = 30
    # AI requests per hour for everyone together (meal estimates, voice and coach). Caps what the Sarvam credits can
    # lose in an hour if accounts are misused. 0 = no shared cap.
    ai_lookups_per_hour_total: int = 150
    # On Render's free plan: ping our own /healthz this often (minutes) so the service never goes idle and sleeps.
    # Must be under Render's 15 minute idle limit. 0 = off (the default, and what you want locally).
    keep_awake_minutes: float = 0

    def now(self) -> datetime:
        return datetime.now(ZoneInfo(self.timezone))

    def today(self) -> date:
        return self.now().date()

    @property
    def keep_awake_url(self) -> str | None:
        """Our own /healthz address, when the self-ping is switched on and we know our public address."""
        if self.keep_awake_minutes <= 0 or not self.public_url:
            return None
        return self.public_url.rstrip("/") + "/healthz"

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def dev_login_enabled(self) -> bool:
        """A no-Google login for local development. Can never be on in a real (https) deployment."""
        return not self.cookie_secure and not self.google_configured

    @property
    def guests_enabled(self) -> bool:
        return self.guest_hours > 0

    @property
    def allowed_email_set(self) -> frozenset[str]:
        return frozenset(normalize_email(e) for e in self.allowed_emails.split(",") if e.strip())

    def production_problems(self) -> list[str]:
        """Things that must be fixed before this is exposed on the internet.

        Messages say WHAT is wrong but never echo the secret (or its length) into logs.
        """
        checks = (
            ("SESSION_SECRET", self.session_secret, MIN_SECRET_LENGTH),
            ("GOOGLE_CLIENT_ID", self.google_client_id, MIN_GOOGLE_ID_LENGTH),
            ("GOOGLE_CLIENT_SECRET", self.google_client_secret, MIN_GOOGLE_SECRET_LENGTH),
        )
        problems = [p for name, value, minimum in checks if (p := _secret_problem(name, value, minimum))]
        if self.database_url == DEFAULT_DATABASE_URL:
            # Render's disk is wiped on every deploy: the local SQLite default would lose everyone's data.
            problems.append("DATABASE_URL is not set (the app would fall back to a temporary local file and lose data)")
        if not self.public_url.startswith("https://"):
            problems.append("PUBLIC_URL must be your site's https address, like https://your-app.onrender.com")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
