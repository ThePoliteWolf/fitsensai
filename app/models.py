from datetime import UTC, date, datetime
from typing import Optional

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Text, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


GUEST_PREFIX = "guest:"  # google_sub of a guest. Google's own ids are plain numbers, so they can't clash.


class User(Base):
    """A person who signed in with Google, or a guest who tried the app without signing in.

    Other tables point at a user through their `owner` column, which holds str(user.id).
    """

    __tablename__ = "users"

    first_sign_in = False  # Transient, set only while handling the sign-in that created this account.

    id: Mapped[int] = mapped_column(primary_key=True)
    google_sub: Mapped[str] = mapped_column(unique=True)  # Google's permanent id for the account
    email: Mapped[str] = mapped_column(unique=True)  # always lowercase
    name: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_login_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    @property
    def owner(self) -> str:
        """The value stored in meals.owner, goals.owner and saved_foods.owner."""
        return str(self.id)

    @property
    def initial(self) -> str:
        return (self.name or self.email)[:1].upper()

    @property
    def is_guest(self) -> bool:
        return self.google_sub.startswith(GUEST_PREFIX)

    @property
    def label(self) -> str:
        """The account's name on screen. A guest's made-up email address is never shown."""
        return "Guest" if self.is_guest else self.email


class ActiveDay(Base):
    """One row per registered account and local calendar day, across devices."""

    __tablename__ = "active_days"

    day: Mapped[date] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


class Goal(Base):
    """Daily targets (one row per owner), plus the body stats they came from."""

    __tablename__ = "goals"

    is_sample = False  # Only true on the unsaved example used for a guest visit.

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(unique=True)
    calories: Mapped[int]
    protein_g: Mapped[int]
    carbs_g: Mapped[int]
    fat_g: Mapped[int]
    # Body stats are optional: the user may type targets by hand.
    weight_kg: Mapped[float | None]
    height_cm: Mapped[float | None]
    age: Mapped[int | None]
    sex: Mapped[str | None]
    activity: Mapped[str | None]
    target_weight_kg: Mapped[float | None]
    pace_kg_per_week: Mapped[float | None]


class WeightEntry(Base):
    """One weigh-in per person per day. Saving again for the same day replaces it."""

    __tablename__ = "weight_entries"
    __table_args__ = (UniqueConstraint("owner", "day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(index=True)
    day: Mapped[date] = mapped_column(Date)
    weight_kg: Mapped[float]


class Preference(Base):
    """Per-person settings. No row means the defaults, so new accounts need nothing written."""

    __tablename__ = "preferences"

    owner: Mapped[str] = mapped_column(primary_key=True)
    roast: Mapped[bool] = mapped_column(default=True)  # tease after protein-poor, high-calorie meals
    # server_default lets db.add_missing_columns() add this to a table that already exists.
    carryover: Mapped[bool] = mapped_column(default=True, server_default=true())  # yesterday's overage lightens today
    diet: Mapped[str | None]


class Activity(Base):
    """One exercise session. Purely a record of what was burned: nothing else reads it."""

    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[str]  # a key of activities.ACTIVITY_TYPES, e.g. "walking"
    minutes: Mapped[int]
    calories: Mapped[float]  # estimated, or typed in by the person
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    workout: Mapped[Optional["WorkoutLog"]] = relationship(cascade="all, delete-orphan")


class WorkoutLog(Base):
    """Snapshot at save time. Deleting a routine has no effect on past workouts."""

    __tablename__ = "workout_logs"

    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), primary_key=True)
    token: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    moves: Mapped[list[dict]] = mapped_column(JSON)
    cardio: Mapped[dict | None] = mapped_column(JSON)
    manual_calories: Mapped[bool]
    training: Mapped[str | None]
    weight_kg: Mapped[float | None]


class WorkoutRoutine(Base):
    __tablename__ = "workout_routines"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(index=True)
    plan: Mapped[dict] = mapped_column(JSON)


class Meal(Base):
    __tablename__ = "meals"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(index=True)
    eaten_on: Mapped[date] = mapped_column(Date, index=True)
    raw_text: Mapped[str] = mapped_column(Text)
    # A key of meal_slots.SLOTS. Empty for meals saved before labels existed (nullable, so the column can be added later).
    slot: Mapped[str | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    items: Mapped[list["MealItem"]] = relationship(
        back_populates="meal", cascade="all, delete-orphan", order_by="MealItem.id"
    )

    def _total(self, field: str) -> float:
        return sum(getattr(item, field) for item in self.items)

    @property
    def calories(self) -> float:
        return self._total("calories")

    @property
    def protein_g(self) -> float:
        return self._total("protein_g")

    @property
    def carbs_g(self) -> float:
        return self._total("carbs_g")

    @property
    def fat_g(self) -> float:
        return self._total("fat_g")


class MealItem(Base):
    __tablename__ = "meal_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    meal_id: Mapped[int] = mapped_column(ForeignKey("meals.id", ondelete="CASCADE"))
    name: Mapped[str]
    quantity: Mapped[float]
    unit: Mapped[str]
    grams: Mapped[float]
    calories: Mapped[float]
    protein_g: Mapped[float]
    carbs_g: Mapped[float]
    fat_g: Mapped[float]
    assumptions: Mapped[str] = mapped_column(Text, default="")

    meal: Mapped[Meal] = relationship(back_populates="items")


class SavedFood(Base):
    """A correction the user asked us to remember, stored per ONE unit.

    e.g. ("dal tadka", "katori") -> 120 kcal. Next time the LLM says "2 katori
    dal tadka" we multiply by 2 instead of trusting its guess.
    """

    __tablename__ = "saved_foods"
    __table_args__ = (UniqueConstraint("owner", "name_key", "unit"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(index=True)
    name_key: Mapped[str]
    unit: Mapped[str]
    name: Mapped[str]  # display name, exactly as the user last saw it
    grams_per_unit: Mapped[float]
    calories_per_unit: Mapped[float]
    protein_g_per_unit: Mapped[float]
    carbs_g_per_unit: Mapped[float]
    fat_g_per_unit: Mapped[float]
