"""Workout pages and the signed-in user's routines and activity log."""
import threading
from collections import OrderedDict
from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import activities, speech, workouts
from app.config import Settings
from app.deps import current_user, get_ai_limiter, get_db, get_settings
from app.exercises import CARDIO, GROUPS, GUIDES, MOTIONS, WARMUPS
from app.languages import BY_SARVAM_CODE, SPOKEN
from app.llm import make_sarvam_asker
from app.models import Activity, User, WorkoutLog, WorkoutRoutine
from app.parser import ParseError
from app.ratelimit import RateLimiter
from app.talk_back_web import audio_response
from app.templating import templates

router = APIRouter(prefix="/workouts", dependencies=[Depends(current_user)])
PRIVATE = {"Cache-Control": "no-store"}


def catalog():
    for exercise in GUIDES.values():
        yield dict(asdict(exercise), motion=MOTIONS.get(exercise.id))


def routines(session: Session, owner: str):
    return session.scalars(select(WorkoutRoutine).where(WorkoutRoutine.owner == owner)
                           .order_by(WorkoutRoutine.id.desc()))


def activity_for(session: Session, owner: str, activity_id: int):
    activity = session.scalar(select(Activity).where(Activity.owner == owner, Activity.id == activity_id))
    if not activity or not activity.workout:
        raise HTTPException(404, "Workout not found.")
    return activity


def workout_day(day: date | None, today: date) -> date:
    if day and day > today:
        raise HTTPException(422, "You can't log exercise in the future.")
    return day or today


@router.get("")
def page(request: Request, user: User = Depends(current_user), session: Session = Depends(get_db),
         activity: int | None = None, day: date | None = None, settings: Settings = Depends(get_settings)):
    today = settings.today()
    day = workout_day(day, today)
    entries = [{"id": row.id, "plan": row.plan} for row in routines(session, user.owner)]
    log = None
    if activity is not None:
        a = activity_for(session, user.owner, activity)
        day = a.day
        log = dict(id=a.id, day=a.day.isoformat(), name=a.workout.name, moves=a.workout.moves,
                   minutes=a.minutes, calories=a.calories if a.workout.manual_calories else None,
                   burned=a.calories, token=a.workout.token, training=a.workout.training,
                   weight_kg=a.workout.weight_kg, cardio=a.workout.cardio)
    equipment = {name: sorted(items) if items is not None else None
                 for name, items in workouts.EQUIPMENT.items()}
    cardio = {i: {"met": option.met, "bursts": option.bursts} for i, option in CARDIO.items()}
    data = dict(catalog=list(catalog()), saved=entries, log=log, trainingMET=workouts.TRAINING_MET,
                defaultTraining=workouts.DEFAULT_TRAINING, warmups=WARMUPS, cardio=cardio,
                weight=activities.body_weight(session, user.owner), equipment=equipment)
    return templates.TemplateResponse(request, "workouts.html", {
        "data": data, "groups": GROUPS, "levels": workouts.LEVELS, "durations": workouts.DURATIONS,
        "languages": SPOKEN, "day": day, "today": today,
    }, headers=PRIVATE)


def charge(limiter: RateLimiter, user: User, feature: str):
    if denied := limiter.try_acquire(f"{feature}:{user.owner}"):
        raise HTTPException(429, denied.explain(f"Hourly limit reached. Try again in {denied.wait_text}."))


@router.post("/interpret")
def interpret(body: workouts.Description, user: User = Depends(current_user), settings: Settings = Depends(get_settings),
              limiter: RateLimiter = Depends(get_ai_limiter)):
    charge(limiter, user, "workout")
    try:
        return workouts.interpret(body, make_sarvam_asker(settings))
    except ParseError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/plan")
def plan(body: workouts.PlanRequest, user: User = Depends(current_user), session: Session = Depends(get_db),
         settings: Settings = Depends(get_settings), limiter: RateLimiter = Depends(get_ai_limiter)):
    if not body.previous:
        for routine in routines(session, user.owner):
            if (routine.plan["preferences"] == body.preferences.model_dump(exclude_none=True)
                    and all(move["id"] in MOTIONS for move in routine.plan["moves"])):
                return {"id": routine.id, "plan": workouts.Routine.model_validate(routine.plan)}
    if body.preferences.groups:
        charge(limiter, user, "workout")
    try:
        return {"id": None, "plan": workouts.generate(body, make_sarvam_asker(settings))}
    except ParseError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/routines")
def save_routine(body: workouts.Routine, user: User = Depends(current_user), session: Session = Depends(get_db)):
    data = body.model_dump(exclude_none=True)
    existing = list(routines(session, user.owner))
    for row in existing:
        if row.plan == data:
            return {"id": row.id, "plan": data}
    if len(existing) >= 50:
        raise HTTPException(409, "Remove a saved routine to make room for this one.")
    row = WorkoutRoutine(owner=user.owner, plan=data)
    session.add(row)
    session.commit()
    return {"id": row.id, "plan": data}


@router.delete("/routines/{routine_id}")
def delete_routine(routine_id: int, user: User = Depends(current_user), session: Session = Depends(get_db)):
    row = session.scalar(select(WorkoutRoutine).where(WorkoutRoutine.owner == user.owner, WorkoutRoutine.id == routine_id))
    if row is None:
        raise HTTPException(404, "Routine not found.")
    session.delete(row)
    session.commit()
    return {"deleted": routine_id}


@router.post("/log")
def log_workout(body: workouts.Completed, activity: int | None = None, day: date | None = None,
                user: User = Depends(current_user),
                session: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    day = workout_day(day, settings.today())
    # A retry of a completed save returns its original activity. Editing requires the owner and activity ID.
    if activity is not None:
        row = activity_for(session, user.owner, activity)
        if row.workout.token != body.token:
            raise HTTPException(409, "Reopen the workout before editing.")
    else:
        row = Activity(owner=user.owner, kind="gym", day=day, workout=WorkoutLog(token=body.token))
        session.add(row)
    workout = row.workout
    training = body.training or workout.training or workouts.DEFAULT_TRAINING
    # Older logs only recorded the final calorie number. Preserve it on unrelated edits.
    keep_legacy = (activity is not None and workout.training is None and not workout.manual_calories
                   and row.minutes == body.minutes and training == workouts.DEFAULT_TRAINING
                   and row.calories > 0 and body.calories is None and not body.cardio)
    if not keep_legacy:
        with session.no_autoflush:
            weight = workout.weight_kg or activities.body_weight(session, user.owner)
        workout.weight_kg = weight
        workout.training = training
        cardio = body.cardio
        weighted_minutes = workouts.TRAINING_MET[training] * (body.minutes - (cardio.minutes if cardio else 0))
        if cardio:
            weighted_minutes += cardio.weighted_minutes
        row.calories = body.calories if body.calories is not None else (
            int(weighted_minutes * weight / 60 + 0.5) if weight else 0)
    workout.cardio = body.cardio.model_dump() if body.cardio else None
    cardio_only = body.cardio and body.minutes == body.cardio.minutes
    row.kind = body.cardio.activity if cardio_only else "gym"
    row.minutes = body.minutes
    row.workout.manual_calories = body.calories is not None
    row.workout.name = body.name
    row.workout.moves = [move.model_dump() for move in body.moves]
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        row = session.scalar(select(Activity).join(WorkoutLog).where(
            Activity.owner == user.owner, WorkoutLog.token == body.token))
        if not row:
            raise
    return {"id": row.id}


# Only speak fixed catalog text. Keep a bounded cache, outside user-specific meal audio.
_audio_locks = [threading.Lock() for _ in range(16)]
_audio_cache: OrderedDict[tuple[int, str], bytes] = OrderedDict()
_cache_lock = threading.Lock()


@router.get("/cue/{exercise_id}/{language}")
def cue(exercise_id: int, language: str, user: User = Depends(current_user), settings: Settings = Depends(get_settings),
        limiter: RateLimiter = Depends(get_ai_limiter), byte_range: str | None = Header(None, alias="Range")):
    if exercise_id not in GUIDES or language not in BY_SARVAM_CODE:
        raise HTTPException(404, "Unavailable exercise or language.")
    key = (exercise_id, language)
    with _audio_locks[exercise_id % len(_audio_locks)]:
        with _cache_lock:
            audio = _audio_cache.get(key)
        if audio is None:
            charge(limiter, user, "workout-audio")
            exercise = GUIDES[exercise_id]
            try:
                audio = speech.speak(settings, f"{exercise.name}. {exercise.cue}", BY_SARVAM_CODE[language])
            except speech.SpeechError as exc:
                raise HTTPException(exc.status_code, str(exc)) from exc
            with _cache_lock:
                _audio_cache[key] = audio
                if len(_audio_cache) > 96:
                    _audio_cache.popitem(last=False)
    return audio_response(audio, byte_range)
