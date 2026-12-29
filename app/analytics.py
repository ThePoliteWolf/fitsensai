"""Optional first-party usage counts. No meal, workout or profile details go into the dashboard."""

import logging
from datetime import UTC, timedelta

from fastapi import Request
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import Settings, normalize_email
from app.models import GUEST_PREFIX, ActiveDay, User

logger = logging.getLogger("uvicorn.error")


def can_view(request: Request, settings: Settings, user: User) -> bool:
    """Bind the signed session to the verified Google identity as well as its local account."""
    admin = normalize_email(settings.analytics_admin_email)
    return (
        bool(admin) and not user.is_guest and not user.google_sub.startswith("dev:")
        and request.session.get("google_sub") == user.google_sub
        and normalize_email(user.email) == admin
    )


def record_visit(request: Request, session: Session, settings: Settings, user: User) -> None:
    if not settings.analytics_admin_email.strip() or user.is_guest or user.google_sub.startswith("dev:"):
        return
    today = settings.today()
    if request.session.get("active_day") == today.isoformat():
        return
    # Called immediately after authentication, before any route has made changes.
    # The cookie saves round trips. The primary key handles concurrent requests and other devices.
    insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else pg_insert
    try:
        session.execute(insert(ActiveDay).values(user_id=user.id, day=today).on_conflict_do_nothing())
        session.execute(delete(ActiveDay).where(ActiveDay.day < today - timedelta(days=29)))
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        logger.warning("Could not record daily activity")
        return
    request.session["active_day"] = today.isoformat()


def dashboard(session: Session, settings: Settings) -> dict:
    now = settings.now()
    today = now.date()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    now_utc = now.astimezone(UTC)
    guest_cutoff = now_utc - timedelta(hours=settings.guest_hours)
    guest = User.google_sub.startswith(GUEST_PREFIX)
    registered = ~guest & ~User.google_sub.startswith("dev:")
    accounts = session.execute(select(
        func.count().filter(registered).label("total"),
        func.count().filter(registered, User.created_at.between(midnight, now_utc)).label("new"),
        func.count().filter(guest, User.created_at > guest_cutoff, User.created_at <= now_utc).label("guests"),
    ).select_from(User)).one()

    day = ActiveDay.day
    month = day.between(today - timedelta(days=29), today)
    week_start = today - timedelta(days=6)
    unique_users = func.count(ActiveDay.user_id.distinct())
    weekly, monthly, first = session.execute(select(
        unique_users.filter(day >= week_start), unique_users, func.min(day),
    ).where(month)).one()
    counts = dict(session.execute(
        select(day, func.count()).where(day.between(week_start, today)).group_by(day)
    ).all())
    # A blank before tracking started is different from a day with zero visitors.
    dates = [week_start + timedelta(days=i) for i in range(7)]
    return {
        "now": now, "timezone": settings.timezone, "total": accounts.total, "new": accounts.new,
        "guests": accounts.guests, "daily": counts.get(today, 0), "weekly": weekly, "monthly": monthly,
        "series": [(d, counts.get(d, 0) if first and d >= first else None) for d in dates],
        "peak": max(counts.values(), default=1),
    }
