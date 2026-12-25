"""User rules at the service level: invite list, adopting old data, deleting accounts."""

from datetime import date

import pytest
from sqlalchemy import select

from app.activities import NewActivity, save_activity
from app.reactions import set_roast
from app.config import LEGACY_OWNER, Settings
from app.google_auth import GoogleProfile
from app.models import Activity, Goal, Meal, MealItem, Preference, SavedFood, User, WeightEntry
from app.parser import ParsedItem
from app.services import save_goal, save_meal
from app.targets import Targets
from app.users import SignInDenied, adopt_legacy_data, delete_account, sign_in
from app.weights import save_weight

SETTINGS = Settings(_env_file=None, admin_email="Admin@Example.com")


def profile(sub="g-1", email="priya@example.com", verified=True, name="Priya") -> GoogleProfile:
    return GoogleProfile(sub, email, verified, name)


def egg(**overrides) -> ParsedItem:
    base = dict(name="Boiled egg", quantity=2, unit="piece", grams=100, calories=155, protein_g=13, carbs_g=1, fat_g=11)
    return ParsedItem(**{**base, **overrides})


def seed_legacy(session):
    save_meal(session, LEGACY_OWNER, date(2026, 1, 5), "old meal", [egg()], remember={0})
    save_goal(session, LEGACY_OWNER, Targets(2000, 120, 220, 60))


# --- sign_in ---

def test_new_user_is_created_with_a_lowercase_email(session):
    user = sign_in(session, SETTINGS, profile(email="Priya@Example.COM"))
    assert user.email == "priya@example.com"
    assert user.owner == str(user.id)


def test_same_google_account_always_maps_to_the_same_user(session):
    first = sign_in(session, SETTINGS, profile())
    second = sign_in(session, SETTINGS, profile(name="Priya Sharma"))
    assert first.id == second.id
    assert second.name == "Priya Sharma"


def test_changed_email_on_the_same_google_account_is_followed(session):
    sign_in(session, SETTINGS, profile(email="old@example.com"))
    user = sign_in(session, SETTINGS, profile(email="new@example.com"))
    assert user.email == "new@example.com"
    assert len(session.scalars(select(User)).all()) == 1


def test_a_different_google_account_cannot_take_over_an_existing_email(session):
    sign_in(session, SETTINGS, profile(sub="g-1", email="priya@example.com"))
    with pytest.raises(SignInDenied, match="already exists"):
        sign_in(session, SETTINGS, profile(sub="g-2", email="priya@example.com"))


def test_unverified_email_is_denied_and_nothing_is_created(session):
    with pytest.raises(SignInDenied, match="verified"):
        sign_in(session, SETTINGS, profile(verified=False))
    assert session.scalars(select(User)).all() == []


def test_user_cap(session):
    capped = Settings(_env_file=None, max_users=1)
    sign_in(session, capped, profile(sub="g-1", email="a@example.com"))
    with pytest.raises(SignInDenied, match="full"):
        sign_in(session, capped, profile(sub="g-2", email="b@example.com"))
    sign_in(session, capped, profile(sub="g-1", email="a@example.com"))  # existing users are unaffected


def test_guest_list_when_set(session):
    invite_only = Settings(_env_file=None, allowed_emails="ok@example.com")
    with pytest.raises(SignInDenied, match="invite-only"):
        sign_in(session, invite_only, profile(email="stranger@example.com"))
    assert sign_in(session, invite_only, profile(sub="g-9", email="OK@example.com"))


# --- adopting the data from before accounts existed ---

def test_the_admin_inherits_the_old_data(session):
    seed_legacy(session)
    admin = sign_in(session, SETTINGS, profile(sub="g-a", email="admin@example.com"))

    assert [m.owner for m in session.scalars(select(Meal))] == [admin.owner]
    assert session.scalar(select(Goal)).owner == admin.owner
    assert session.scalar(select(SavedFood)).owner == admin.owner


def test_admin_email_matching_ignores_case(session):
    seed_legacy(session)
    admin = sign_in(session, SETTINGS, profile(sub="g-a", email="ADMIN@example.COM"))
    assert session.scalar(select(Meal)).owner == admin.owner


def test_a_stranger_who_signs_in_first_does_not_get_the_old_data(session):
    seed_legacy(session)
    sign_in(session, SETTINGS, profile(sub="g-s", email="stranger@example.com"))

    assert session.scalar(select(Meal)).owner == LEGACY_OWNER
    assert session.scalar(select(Goal)).owner == LEGACY_OWNER

    admin = sign_in(session, SETTINGS, profile(sub="g-a", email="admin@example.com"))  # admin arrives later
    assert session.scalar(select(Meal)).owner == admin.owner


def test_without_an_admin_email_nobody_inherits(session):
    seed_legacy(session)
    sign_in(session, Settings(_env_file=None), profile(email="admin@example.com"))
    assert session.scalar(select(Meal)).owner == LEGACY_OWNER


def test_adoption_is_safe_to_repeat(session):
    seed_legacy(session)
    admin = sign_in(session, SETTINGS, profile(sub="g-a", email="admin@example.com"))
    sign_in(session, SETTINGS, profile(sub="g-a", email="admin@example.com"))
    adopt_legacy_data(session, admin)
    session.commit()
    assert len(session.scalars(select(Meal)).all()) == 1


def test_adoption_keeps_the_admins_own_goal_and_saved_foods_on_clashes(session):
    admin = sign_in(session, Settings(_env_file=None), profile(sub="g-a", email="admin@example.com"))
    save_goal(session, admin.owner, Targets(1800, 100, 200, 50))
    save_meal(session, admin.owner, date(2026, 1, 6), "mine", [egg(calories=120)], remember={0})
    seed_legacy(session)  # a legacy goal and a saved "Boiled egg/piece" that clash with the admin's

    adopt_legacy_data(session, admin)
    session.commit()

    goal = session.scalar(select(Goal))
    assert goal.calories == 1800 and goal.owner == admin.owner
    foods = session.scalars(select(SavedFood)).all()
    assert len(foods) == 1 and foods[0].calories_per_unit == 60  # the admin's own version won


# --- deleting an account ---

def test_delete_account_removes_everything_of_that_user_only(session):
    priya = sign_in(session, SETTINGS, profile(sub="g-p", email="priya@example.com"))
    rahul = sign_in(session, SETTINGS, profile(sub="g-r", email="rahul@example.com"))
    for user in (priya, rahul):
        save_meal(session, user.owner, date(2026, 1, 5), f"{user.name} meal", [egg()], remember={0})
        save_goal(session, user.owner, Targets(2000, 120, 220, 60))
        save_weight(session, user.owner, date(2026, 1, 5), 70.0)
        save_activity(session, user.owner, date(2026, 1, 5), NewActivity("walking", 30, 120))
        set_roast(session, user.owner, False)

    delete_account(session, priya)

    assert session.get(User, priya.id) is None
    assert {m.owner for m in session.scalars(select(Meal))} == {rahul.owner}
    assert {g.owner for g in session.scalars(select(Goal))} == {rahul.owner}
    assert {f.owner for f in session.scalars(select(SavedFood))} == {rahul.owner}
    assert {w.owner for w in session.scalars(select(WeightEntry))} == {rahul.owner}
    assert {a.owner for a in session.scalars(select(Activity))} == {rahul.owner}
    assert {p.owner for p in session.scalars(select(Preference))} == {rahul.owner}
    assert len(session.scalars(select(MealItem)).all()) == 1  # Priya's meal items went with her meal
