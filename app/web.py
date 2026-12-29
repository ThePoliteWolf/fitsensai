import json
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app import activities, carryover, coach, meal_scans, meal_slots, reactions, services, talk_back
from app.auth import landing_page
from app.config import Settings
from app.deps import current_user, get_ai_limiter, get_ask_llm, get_db, get_settings, get_talk_back
from app.forms import items_from_form, stats_from_form, targets_from_form
from app.languages import BY_SARVAM_CODE, Language
from app.llm import TranscriptionError, make_sarvam_asker, transcribe_with_sarvam
from app.models import Goal, User
from app.parser import MEAL_TEXT_LIMIT, MEAL_TEXT_TOO_LONG, AskLLM, ParsedItem, ParseError, parse_meal
from app.ratelimit import RateLimiter
from app.targets import calculate_targets
from app.templating import templates

home_router = APIRouter()
router = APIRouter(dependencies=[Depends(current_user)])
USUAL_CHIPS = 6
RECORDING_SIZE_LIMIT = 8 * 1024 * 1024
FUTURE_MEAL = "Meals can't be logged for a future day."
FOCUSES = {"lose": "Lose weight", "muscle": "Build muscle", "maintain": "Maintain weight"}


def _home_url(day: date) -> str:
    return f"/?day={day.isoformat()}"


def _day_title(day: date, today: date) -> str:
    if day == today:
        return "Today"
    if day == today - timedelta(days=1):
        return "Yesterday"
    return day.strftime("%a, %d %b")


def _parse_problem(request: Request, message: str) -> Response:
    """Show a parse problem beside the text box (the review sheet stays closed)."""
    response = templates.TemplateResponse(request, "_message.html", {"message": message})
    response.headers["HX-Retarget"] = "#parse-error"
    response.headers["HX-Reswap"] = "innerHTML"
    return response


def _carry(session: Session, owner: str, goal: Goal | None, day: date, today: date) -> int:
    """kcal taken off the calorie goal because of yesterday.

    Carry-over is a "what can I eat today" idea, so it only applies to today. Browsing an older day is just a record
    of it against the normal goal (the Progress chart still marks which past days had a lighter target).
    """
    return carryover.carryover_for_day(session, owner, goal, day) if day == today else 0


def _calories_left_after(session: Session, goal: Goal | None, today: date, items: list[ParsedItem]) -> float | None:
    """What the home ring will show once `items` are added today, or None without a goal."""
    if goal is None:
        return None
    owner = goal.owner
    eaten = services.totals_for(services.meals_for_day(session, owner, today)).calories
    return goal.calories - _carry(session, owner, goal, today, today) - eaten - sum(item.calories for item in items)


@home_router.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    day: date | None = None,
    saved: str = "",
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    # Only the public tour can skip authentication. Even stale sessions and dashboard
    # deep links must pass the same expiry and access checks as other private routes.
    headers = {"Cache-Control": "private, no-store", "Vary": "Cookie"}
    dashboard_request = day is not None or saved or request.headers.get("HX-Request")
    if "user_id" not in request.session and not dashboard_request:
        return landing_page(request, settings)

    user = current_user(request, session, settings)
    today = settings.today()
    day = min(day or today, today)  # no logging into the future
    owner = user.owner
    meals = services.meals_for_day(session, owner, day)
    goal = services.daily_goal(session, user)
    carry = _carry(session, owner, goal, day, today)
    calorie_target = goal.calories - carry if goal else None
    reaction = None
    if saved.isdigit():  # set by the redirect straight after "Add to log"
        roast = reactions.roast_enabled(session, owner)
        # Don't praise or criticise someone for crossing an example target.
        if goal and goal.is_sample:
            reaction = reactions.reaction_for_saved_meal(meals, int(saved), None, roast)
        else:
            reaction = reactions.reaction_for_saved_meal(meals, int(saved), goal, roast, calorie_target)
    context = {
        "user": user,
        "welcome": request.session.pop("welcome", False) and goal is None and not user.is_guest and day == today,
        "focuses": FOCUSES,
        "day": day,
        "today": today,
        "title": _day_title(day, today),
        "meals": meals,
        "goal": goal,
        "carry": carry,  # kcal taken off today's target because of yesterday
        "calorie_target": calorie_target,  # what the ring counts down from (the goal, less the carry-over)
        "reaction": reaction,
        "totals": services.totals_for(meals),
        # 7-day strip that always contains the selected day.
        "week": services.calories_by_day(session, owner, end=min(today, day + timedelta(days=3))),
        "usuals": services.recent_saved_foods(session, owner, USUAL_CHIPS),
        "meal_text_limit": MEAL_TEXT_LIMIT,
        "activity": activities.day_summary(session, owner, day),
        "tz": settings.timezone,
    }
    return templates.TemplateResponse(request, "home.html", context, headers=headers)


@router.post("/transcribe", response_class=JSONResponse)
async def transcribe(
    request: Request,
    user: User = Depends(current_user),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_ai_limiter),
):
    async with request.form(max_files=1, max_fields=0) as form:
        upload = form.get("audio")
        if not isinstance(upload, UploadFile):
            return JSONResponse({"error": "Choose a recording first."}, status_code=400)
        audio = await upload.read(RECORDING_SIZE_LIMIT + 1)
    if not audio:
        return JSONResponse({"error": "The recording was empty. Try recording again."}, status_code=400)
    if len(audio) > RECORDING_SIZE_LIMIT:
        return JSONResponse({"error": "That recording is too large. Try a shorter recording."}, status_code=413)
    if denied := limiter.try_acquire(f"voice:{user.owner}"):
        own_limit = "You’ve reached your hourly voice logging limit. Type your meal or try again later."
        return JSONResponse(
            {"error": denied.explain(own_limit)},
            status_code=429,
            headers={"Retry-After": str(denied.seconds)},
        )
    try:
        heard = await run_in_threadpool(
            transcribe_with_sarvam, settings, audio, upload.filename or "meal.webm",
            upload.content_type or "",
        )
    except TranscriptionError as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)
    answer_in = talk_back.reply_language(heard.language_code, heard.language_confidence)
    return JSONResponse({"transcript": heard.text, "reply_language": answer_in.sarvam})


@router.post("/parse", response_class=HTMLResponse)
def parse(
    request: Request,
    text: str = Form(""),
    day: date = Form(),
    reply_language: str = Form(""),  # set by app.js only for a fresh recording, and only if replies are switched on
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ask_llm: AskLLM = Depends(get_ask_llm),
    limiter: RateLimiter = Depends(get_ai_limiter),
    replies: talk_back.Replies = Depends(get_talk_back),
):
    text = text.strip()
    if not text:
        return _parse_problem(request, "Type what you ate first.")
    if len(text) > MEAL_TEXT_LIMIT:
        return _parse_problem(request, MEAL_TEXT_TOO_LONG)
    if day > settings.today():
        return _parse_problem(request, FUTURE_MEAL)
    if denied := limiter.try_acquire(user.owner):  # each AI lookup uses the shared free quota
        return _parse_problem(request, denied.explain(
            f"You've used your {settings.ai_lookups_per_hour} food lookups for this hour. "
            f"Try again in {denied.wait_text}."))
    saved = services.list_saved_foods(session, user.owner)
    try:
        items = parse_meal(text, ask_llm, [(f.name, f.unit) for f in saved])
    except ParseError as exc:
        return _parse_problem(request, str(exc))
    if not items:
        return _parse_problem(request, "I couldn't find any food in that. Try again?")
    items = services.apply_saved_foods(items, saved)
    today = settings.today()
    reply_url = None
    if language := BY_SARVAM_CODE.get(reply_language):
        goal = services.daily_goal(session, user) if day == today else None
        left = _calories_left_after(session, goal, today, items)
        summary = talk_back.describe(items, left, sample=bool(goal and goal.is_sample))
        reply = replies.add(user.owner, summary, language)
        reply_url = f"/talk-back/{reply.token}"  # the audio is only made when the browser asks for it
    return _review(request, day, settings, items, text, reply_url=reply_url, language=language)


def _review(request: Request, day: date, settings: Settings, items: list[ParsedItem], text: str,
            reply_url: str | None = None, scan: str | None = None, language: Language | None = None) -> Response:
    # Guess the meal from the time of day, but only for today: a meal logged for an older day shouldn't be mislabelled.
    slot = meal_slots.suggest_slot(settings.now().hour) if day == settings.today() else None
    return templates.TemplateResponse(
        request, "_preview.html", {"items": items, "raw_text": text, "day": day, "slot": slot,
                                   "reply_url": reply_url, "scan": scan, "language": language},
        headers={"Cache-Control": "no-store"})


@router.post("/scan/{mode}", response_class=HTMLResponse)
async def scan(
    request: Request, mode: Literal["meal", "label"], day: date,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_ai_limiter),
):
    if day > settings.today():
        return JSONResponse({"error": FUTURE_MEAL}, status_code=400)
    # The camera sheet sends a resized JPEG. Bound the stream even without Content-Length.
    if request.headers.get("content-type") != "image/jpeg":
        return JSONResponse({"error": "Choose a photo to scan."}, status_code=415)
    image = bytearray()
    async for chunk in request.stream():
        if len(image) + len(chunk) > meal_scans.MAX_IMAGE_BYTES:
            return JSONResponse({"error": "Photo too large. Try a smaller image."}, status_code=413)
        image.extend(chunk)
    if not image.startswith(b"\xff\xd8\xff") or not image.endswith(b"\xff\xd9"):
        return JSONResponse({"error": "Couldn’t read that photo. Choose another image."}, status_code=400)
    owner = user.owner
    if denied := limiter.try_acquire(owner):
        return JSONResponse({"error": denied.explain(f"Food lookup limit reached. Try again in {denied.wait_text}.")},
                            status_code=429, headers={"Retry-After": str(denied.seconds)})
    # Read any saved portions up front and release the connection while Sarvam processes the image.
    saved = await run_in_threadpool(services.list_saved_foods, session, owner) if mode == "meal" else []
    await run_in_threadpool(session.close)
    try:
        if mode == "label":
            item = await meal_scans.read_label(settings, bytes(image))
            return _review(request, day, settings, [item], item.name, scan=mode)
        text = await run_in_threadpool(meal_scans.describe_photo, settings, bytes(image))
        items = await run_in_threadpool(parse_meal, text, make_sarvam_asker(settings),
                                        [(food.name, food.unit) for food in saved])
        if not items:
            raise ParseError("Couldn’t identify food in that photo. Try another or type the meal.")
        return _review(request, day, settings, services.apply_saved_foods(items, saved), text, scan=mode)
    except ParseError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)


@router.post("/meals")
async def add_meal(
    request: Request,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    form = await request.form()
    try:
        day = date.fromisoformat(str(form.get("day", "")))
        if day > settings.today():
            raise ValueError(FUTURE_MEAL)
        raw_text = str(form.get("raw_text", ""))
        if len(raw_text) > MEAL_TEXT_LIMIT:
            raise ValueError(MEAL_TEXT_TOO_LONG)
        items, remember = items_from_form(form)
        if form.get("scan") in ("meal", "label"):
            raw_text = ", ".join(f"{item.quantity:g} {item.unit} {item.name}" for item in items)[:MEAL_TEXT_LIMIT]
        slot = meal_slots.parse_slot(str(form.get("slot", "")))
    except ValueError as exc:
        # The preview form targets #save-error, so the problem shows under the
        # table without throwing away the user's edits.
        return templates.TemplateResponse(request, "_message.html", {"message": f"Can't save: {exc}"})
    meal = services.save_meal(session, user.owner, day, raw_text, items, remember, slot)
    # Tell the browser the save really worked: it clears the saved draft, then moves on (and reacts to the meal).
    saved_event = json.dumps({"mealSaved": {"url": f"{_home_url(day)}&saved={meal.id}"}})
    return Response(status_code=204, headers={"HX-Trigger": saved_event})


@router.post("/meals/{meal_id}/delete")
def remove_meal(meal_id: int, day: date = Form(), user: User = Depends(current_user), session: Session = Depends(get_db)):
    services.delete_meal(session, user.owner, meal_id)
    return RedirectResponse(_home_url(day), status_code=303)


@router.get("/goals", response_class=HTMLResponse)
def goals_page(request: Request, focus: str = "", user: User = Depends(current_user), session: Session = Depends(get_db)):
    goal = services.daily_goal(session, user)
    # Sample numbers explain the dashboard but should never be submitted as personal defaults.
    personal = goal if goal and not goal.is_sample else None
    return templates.TemplateResponse(request, "goals.html", {
        "goal": goal, "targets": personal, "stats": personal,
        "focus": focus if focus in FOCUSES else "", "focuses": FOCUSES,
        "diet_options": coach.DIET_LABELS.items(), "diet": coach.get_diet(session, user.owner),
    }, headers={"Cache-Control": "no-store"})


@router.post("/goals/calculate", response_class=HTMLResponse)
async def goals_calculate(request: Request):
    form = await request.form()
    try:
        stats = stats_from_form(form)
    except ValueError as exc:
        return templates.TemplateResponse(request, "_message.html", {"message": f"Check your details: {exc}"},
                                          headers={"HX-Retarget": "#calc-error"})
    targets = calculate_targets(stats)
    return templates.TemplateResponse(
        request, "_goal_targets.html", {"targets": targets, "stats": stats, "calculated": True})


@router.post("/goals/save", response_class=HTMLResponse)
async def goals_save(request: Request, user: User = Depends(current_user), session: Session = Depends(get_db),
                     diet: coach.Diet | None = Form(None)):
    form = await request.form()
    try:
        targets = targets_from_form(form)
        stats = stats_from_form(form) if form.get("weight_kg") else None
    except ValueError as exc:
        return templates.TemplateResponse(request, "_message.html", {"message": f"Can't save: {exc}"})
    if diet:
        # Commit the optional preference and reviewed targets together.
        coach.set_diet(session, user.owner, diet, commit=False)
    services.save_goal(session, user.owner, targets, stats)
    return Response(status_code=204, headers={"HX-Redirect": "/"})
