"""Workout pages and the signed-in user's routines and activity log."""
import threading
from collections import OrderedDict
from dataclasses import asdict

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import activities, speech, workouts
from app.config import Settings
from app.deps import current_user, get_ai_limiter, get_db, get_settings
from app.exercises import EXERCISES, GROUPS, MEDIA, MOTIONS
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
    for exercise in EXERCISES.values():
        i = exercise.id
        media = MEDIA.get(str(i), {})
        images = [f"/static/exercises/{i}-{n}.{'jpg' if i == 1091 else 'png'}"
                  for n, _ in enumerate(media.get("images", []))]
        video = f"/static/exercises/{i}.mp4" if media.get("video") else None
        yield dict(asdict(exercise), pictures=images, movie=video, sources=media, motion=MOTIONS.get(str(i)),
                   thumbnail=images[0] if images else (f"/static/exercises/{i}.jpg" if video else None),
                   artist={957: "utkb", 1091: "clafal"}.get(i, "Everkinetic"))


def routines(session: Session, owner: str):
    return session.scalars(select(WorkoutRoutine).where(WorkoutRoutine.owner == owner)
                           .order_by(WorkoutRoutine.id.desc()))


def activity_for(session: Session, owner: str, activity_id: int):
    activity = session.scalar(select(Activity).where(Activity.owner == owner, Activity.id == activity_id))
    if not activity or not activity.workout:
        raise HTTPException(404, "Workout not found.")
    return activity


@router.get("")
def page(request: Request, user: User = Depends(current_user), session: Session = Depends(get_db),
         activity: int | None = None):
    entries = [{"id": row.id, "plan": row.plan} for row in routines(session, user.owner)]
    log = None
    if activity is not None:
        a = activity_for(session, user.owner, activity)
        log = dict(id=a.id, day=a.day.isoformat(), name=a.workout.name, moves=a.workout.moves,
                   minutes=a.minutes, calories=a.calories if a.workout.manual_calories else None,
                   burned=a.calories, token=a.workout.token)
    equipment = {name: sorted(items) if items is not None else None
                 for name, items in workouts.EQUIPMENT.items()}
    data = dict(catalog=list(catalog()), saved=entries, log=log,
                weight=activities.body_weight(session, user.owner), equipment=equipment)
    return templates.TemplateResponse(request, "workouts.html", {
        "data": data, "groups": GROUPS, "levels": workouts.LEVELS, "durations": workouts.DURATIONS,
        "languages": SPOKEN,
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
            if routine.plan["preferences"] == body.preferences.model_dump():
                return {"id": routine.id, "plan": workouts.Routine.model_validate(routine.plan)}
    charge(limiter, user, "workout")
    try:
        return {"id": None, "plan": workouts.generate(body, make_sarvam_asker(settings))}
    except ParseError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/routines")
def save_routine(body: workouts.Routine, user: User = Depends(current_user), session: Session = Depends(get_db)):
    data = body.model_dump()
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
def log_workout(body: workouts.Completed, activity: int | None = None, user: User = Depends(current_user),
                session: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    # A retry of a completed save returns its original activity. Editing requires the owner and activity ID.
    if activity is not None:
        row = activity_for(session, user.owner, activity)
        if row.workout.token != body.token:
            raise HTTPException(409, "Reopen the workout before editing.")
    else:
        row = Activity(owner=user.owner, kind="gym", day=settings.today(), workout=WorkoutLog(token=body.token))
        session.add(row)
    with session.no_autoflush:
        weight = activities.body_weight(session, user.owner)
    row.minutes = body.minutes
    # No weigh-in or watch reading: leave burn unestimated. A missing value contributes zero to totals.
    row.calories = body.calories or (activities.estimate_calories("gym", row.minutes, weight) if weight else 0)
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
    if exercise_id not in EXERCISES or language not in BY_SARVAM_CODE:
        raise HTTPException(404, "Unavailable exercise or language.")
    key = (exercise_id, language)
    with _audio_locks[exercise_id % len(_audio_locks)]:
        with _cache_lock:
            audio = _audio_cache.get(key)
        if audio is None:
            charge(limiter, user, "workout-audio")
            exercise = EXERCISES[exercise_id]
            try:
                audio = speech.speak(settings, f"{exercise.name}. {exercise.cue}", BY_SARVAM_CODE[language])
            except speech.SpeechError as exc:
                raise HTTPException(exc.status_code, str(exc)) from exc
            with _cache_lock:
                _audio_cache[key] = audio
                if len(_audio_cache) > 96:
                    _audio_cache.popitem(last=False)
    return audio_response(audio, byte_range)
