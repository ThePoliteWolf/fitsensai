"""The signed-in user's next-meal coach."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app import carryover, coach, services
from app.config import Settings
from app.deps import current_user, get_ai_limiter, get_db, get_settings
from app.llm import make_sarvam_asker
from app.models import User
from app.parser import AskLLM, ParseError
from app.ratelimit import RateLimiter
from app.templating import templates

router = APIRouter(dependencies=[Depends(current_user)])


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
        wait = limiter.try_acquire(f"coach:{user.owner}")
        if wait:
            minutes = -(-wait // 60)
            context["error"] = f"You’ve reached the coach’s hourly limit. Try again in about {minutes} min."
        else:
            usuals = [food.name[:80] for food in services.recent_saved_foods(session, user.owner, 6)]
            try:
                context["options"] = coach.suggest_meals(diet, remaining, context["logged"], usuals, ask)
            except ParseError as exc:
                context["error"] = str(exc)
    template = "_coach_panel.html" if request.headers.get("HX-Request") == "true" else "coach.html"
    return templates.TemplateResponse(request, template, context, headers={"Cache-Control": "no-store"})
