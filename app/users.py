"""Who may sign in, creating users, and what happens to their data. No HTTP in here."""

import math
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.config import LEGACY_OWNER, Settings, normalize_email
from app.google_auth import GoogleProfile
from app.models import GUEST_PREFIX, ActiveDay, Activity, Goal, Meal, Preference, SavedFood, User, WeightEntry, WorkoutRoutine
from app.timeutil import as_utc

# Guests need a unique email. The .invalid domain is reserved, so it can never belong to a real Google account.
GUEST_EMAIL_DOMAIN = "guest.invalid"


class SignInDenied(Exception):
    """The person is a real Google user but we won't let them in. The message is safe to show."""


def _is_guest():
    return User.google_sub.startswith(GUEST_PREFIX)


def count_users(session: Session) -> int:
    """Google accounts. Guests aren't counted, so they can't fill the places that MAX_USERS keeps for real people."""
    return session.scalar(select(func.count()).select_from(User).where(~_is_guest())) or 0


def count_guests(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(User).where(_is_guest())) or 0


def count_unclaimed_meals(session: Session) -> int:
    """Meals saved before accounts existed that no account has inherited yet."""
    return session.scalar(select(func.count()).select_from(Meal).where(Meal.owner == LEGACY_OWNER)) or 0


def get_user(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)


def is_allowed(settings: Settings, email: str) -> bool:
    """Invite list: empty means everyone may join; otherwise only the listed emails."""
    allowed = settings.allowed_email_set
    return not allowed or normalize_email(email) in allowed


def sign_in(session: Session, settings: Settings, profile: GoogleProfile) -> User:
    """Apply the rules for a verified Google profile and return the user (created if new)."""
    email = normalize_email(profile.email)
    if not profile.email_verified:
        raise SignInDenied("Your Google email address isn't verified, so I can't let you in.")
    if not is_allowed(settings, email):
        raise SignInDenied("This app is invite-only, and that email isn't on the list.")

    user = session.scalar(select(User).where(User.google_sub == profile.sub))
    created = user is None
    if user is None:
        if session.scalar(select(User).where(User.email == email)) is not None:
            raise SignInDenied("An account with that email already exists. Ask the app owner for help.")
        if count_users(session) >= settings.max_users:
            raise SignInDenied("The app is full right now. Ask the owner to make room.")
        user = User(google_sub=profile.sub, email=email, name=profile.name)
        session.add(user)
        session.flush()  # we need user.id below
    else:
        user.email = email  # people can change their Google address
        user.name = profile.name or user.name
    user.last_login_at = datetime.now(UTC)
    user.first_sign_in = created

    if settings.admin_email and email == normalize_email(settings.admin_email):
        adopt_legacy_data(session, user)
    session.commit()
    return user


def guest_expires_at(settings: Settings, user: User) -> datetime:
    return as_utc(user.created_at) + timedelta(hours=settings.guest_hours)


def is_expired_guest(settings: Settings, user: User) -> bool:
    """True for a guest past their time. Every guest counts as expired once guests are switched off."""
    return user.is_guest and guest_expires_at(settings, user) <= datetime.now(UTC)


def guest_hours_left(settings: Settings, user: User) -> int | None:
    """Whole hours, rounded up, until a guest is deleted. None for Google accounts."""
    if not user.is_guest:
        return None
    seconds = (guest_expires_at(settings, user) - datetime.now(UTC)).total_seconds()
    return max(1, math.ceil(seconds / 3600))


def start_guest(session: Session, settings: Settings) -> User:
    """A new guest account, which `purge_expired_guests` deletes after `settings.guest_hours`."""
    purge_expired_guests(session, settings)  # frees their places first
    if count_guests(session) >= settings.max_guests:
        raise SignInDenied("All guest places are taken right now. Try again later, or continue with Google.")
    token = secrets.token_hex(8)
    user = User(google_sub=f"{GUEST_PREFIX}{token}", email=f"guest-{token}@{GUEST_EMAIL_DOMAIN}", name="Guest")
    session.add(user)
    session.commit()
    return user


def purge_expired_guests(session: Session, settings: Settings) -> int:
    """Delete every expired guest and everything they saved. Returns how many were deleted."""
    cutoff = datetime.now(UTC) - timedelta(hours=settings.guest_hours)
    expired = session.scalars(select(User).where(_is_guest(), User.created_at <= cutoff)).all()
    for user in expired:
        delete_account(session, user)
    return len(expired)


def adopt_legacy_data(session: Session, user: User) -> None:
    """Hand the data saved before accounts existed (owner "me") to this user. Safe to repeat."""
    session.execute(update(Meal).where(Meal.owner == LEGACY_OWNER).values(owner=user.owner))

    have = {(f.name_key, f.unit) for f in session.scalars(select(SavedFood).where(SavedFood.owner == user.owner))}
    for food in session.scalars(select(SavedFood).where(SavedFood.owner == LEGACY_OWNER)):
        if (food.name_key, food.unit) in have:
            session.delete(food)  # the user already has their own version
        else:
            food.owner = user.owner

    legacy_goal = session.scalar(select(Goal).where(Goal.owner == LEGACY_OWNER))
    if legacy_goal is not None:
        if session.scalar(select(Goal).where(Goal.owner == user.owner)) is None:
            legacy_goal.owner = user.owner
        else:
            session.delete(legacy_goal)


def delete_account(session: Session, user: User) -> None:
    """Remove the user and everything they stored."""
    if not user.is_guest:
        session.execute(delete(ActiveDay).where(ActiveDay.user_id == user.id))
    for meal in session.scalars(select(Meal).where(Meal.owner == user.owner)):
        session.delete(meal)  # cascades to the meal's items
    for food in session.scalars(select(SavedFood).where(SavedFood.owner == user.owner)):
        session.delete(food)
    for entry in session.scalars(select(WeightEntry).where(WeightEntry.owner == user.owner)):
        session.delete(entry)
    for activity in session.scalars(select(Activity).where(Activity.owner == user.owner)):
        session.delete(activity)
    for routine in session.scalars(select(WorkoutRoutine).where(WorkoutRoutine.owner == user.owner)):
        session.delete(routine)
    preference = session.get(Preference, user.owner)
    if preference is not None:
        session.delete(preference)
    goal = session.scalar(select(Goal).where(Goal.owner == user.owner))
    if goal is not None:
        session.delete(goal)
    session.delete(user)
    session.commit()
