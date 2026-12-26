"""The signed-in user's next-meal coach, and its meal ideas read aloud."""

import re

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from sqlalchemy.orm import Session

from app import carryover, coach, services, speech
from app.config import Settings
from app.deps import current_user, get_ai_limiter, get_db, get_settings, get_speech_clips
from app.languages import BY_SARVAM_CODE, ENGLISH
from app.llm import make_sarvam_asker
from app.models import User
from app.parser import AskLLM, ParseError
from app.ratelimit import RateLimiter
from app.templating import templates

router = APIRouter(dependencies=[Depends(current_user)])
CLIP_BROWSER_CACHE = "private, max-age=86400"  # a clip for one meal in one language never changes
BYTE_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


def get_coach_asker(settings: Settings = Depends(get_settings)) -> AskLLM:
    return make_sarvam_asker(settings)


def _context(user: User, session: Session, settings: Settings) -> dict:
    today = settings.today()
    diet = coach.get_diet(session, user.owner)
    goal = services.get_goal(session, user.owner)
    # One day of saved meals. Use the same calorie target as today's home screen.
    logged = services.totals_for(services.meals_for_day(session, user.owner, today))
    remaining = None
    if goal is not None:
        adjustment = carryover.carryover_for_day(session, user.owner, goal, today)
        remaining = coach.daily_budget(goal, goal.calories - adjustment, logged)
    return {
        "diet": diet,
        "diet_label": coach.DIET_LABELS.get(diet),
        "diet_options": coach.DIET_LABELS.items(),
        "logged": logged,
        "remaining": remaining,
    }


@router.get("/coach", response_class=HTMLResponse)
def page(
    request: Request,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    return templates.TemplateResponse(
        request, "coach.html", _context(user, session, settings), headers={"Cache-Control": "no-store"}
    )


@router.post("/coach", response_class=HTMLResponse)
def suggest(
    request: Request,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ask: AskLLM = Depends(get_coach_asker),
    limiter: RateLimiter = Depends(get_ai_limiter),
):
    context = _context(user, session, settings)
    diet, remaining = context["diet"], context["remaining"]
    if diet and remaining is not None:
        if denied := limiter.try_acquire(f"coach:{user.owner}"):
            context["error"] = denied.explain(f"You’ve reached the coach’s hourly limit. Try again in {denied.wait_text}.")
        else:
            usuals = [food.name[:80] for food in services.recent_saved_foods(session, user.owner, 6)]
            try:
                context["options"] = coach.suggest_meals(diet, remaining, context["logged"], usuals, ask)
            except ParseError as exc:
                context["error"] = str(exc)
    template = "_coach_panel.html" if request.headers.get("HX-Request") == "true" else "coach.html"
    return templates.TemplateResponse(request, template, context, headers={"Cache-Control": "no-store"})


@router.get("/coach/listen/{meal_id}")
def listen(
    meal_id: str,
    lang: str = ENGLISH.sarvam,
    user: User = Depends(current_user),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_ai_limiter),
    clips: dict = Depends(get_speech_clips),
    range_header: str | None = Header(None, alias="Range"),
):
    """One meal idea from the catalog, spoken in `lang` (a Sarvam code such as ta-IN), as MP3.

    Each clip is made once and then served from memory: replaying it costs nothing and isn't counted against the
    hourly AI limits. Only catalog meals in supported languages exist, so the memory it can use is capped too.
    """
    meal, language = coach.MEALS_BY_ID.get(meal_id), BY_SARVAM_CODE.get(lang)
    if meal is None or language is None:
        return JSONResponse({"error": "That meal idea or language isn't available."}, status_code=404)
    key = (meal.id, language.sarvam)
    if (clip := clips.get(key)) is None:
        if denied := limiter.try_acquire(f"listen:{user.owner}"):
            own_limit = f"You’ve reached the hourly limit for listening. Try again in {denied.wait_text}."
            return JSONResponse(
                {"error": denied.explain(own_limit)}, status_code=429, headers={"Retry-After": str(denied.seconds)})
        try:
            clip = clips[key] = speech.speak_meal(settings, meal, language)
        except speech.SpeechError as exc:
            return JSONResponse({"error": str(exc)}, status_code=exc.status_code)
    return audio_response(clip, range_header)


def byte_range(range_header: str | None, size: int) -> range | None:
    """The bytes a `Range: bytes=start-end` header asks for (empty if none exist), or None to send them all."""
    asked = BYTE_RANGE.fullmatch(range_header or "")
    if not asked or asked.groups() == ("", ""):  # several ranges are allowed to get the whole file instead
        return None
    first, last = asked.groups()
    if not first:  # "bytes=-500" means the last 500 bytes
        return range(max(size - int(last), 0), size)
    if last and int(last) < int(first):  # not a valid range, so it's ignored
        return None
    return range(int(first), min(int(last) + 1, size) if last else size)


def audio_response(clip: bytes, range_header: str | None) -> Response:
    """The MP3, or the part of it the browser asked for. Safari won't play audio without byte ranges."""
    headers = {"Cache-Control": CLIP_BROWSER_CACHE, "Accept-Ranges": "bytes"}
    wanted = byte_range(range_header, len(clip))
    if wanted is None:
        return Response(clip, media_type="audio/mpeg", headers=headers)
    if not wanted:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{len(clip)}"})
    headers["Content-Range"] = f"bytes {wanted.start}-{wanted.stop - 1}/{len(clip)}"
    return Response(clip[wanted.start:wanted.stop], status_code=206, media_type="audio/mpeg", headers=headers)
