"""The Progress page: am I on track, plus the weight log."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app import carryover, charts, progress, services, weights
from app.config import Settings
from app.deps import current_user, get_db, get_settings
from app.models import User
from app.templating import templates

router = APIRouter(dependencies=[Depends(current_user)])

CHART_DAYS = 14  # full days shown in the calorie chart
VERDICT_DAYS = 7  # the verdict looks at the most recent of those
WEIGHT_CHART_DAYS = 90
RECENT_WEIGHINS = 5


def _page(
    request: Request, user: User, session: Session, settings: Settings,
    error: str | None = None, entered: dict[str, str] | None = None, status: int = 200,
):
    owner, today = user.owner, settings.today()
    goal = services.daily_goal(session, user)
    latest = weights.latest_weight(session, owner)
    history = weights.weights_since(session, owner, today - timedelta(days=WEIGHT_CHART_DAYS))
    context = {
        "user": user, "today": today, "goal": goal, "error": error, "entered": entered, "latest": latest,
        "recent": weights.recent_weights(session, owner, RECENT_WEIGHINS),
        "change_7": weights.change_over(history, 7),
        "change_30": weights.change_over(history, 30),
        "weight_chart": charts.weight_chart(
            [(entry.day, entry.weight_kg) for entry in history], goal.target_weight_kg if goal else None),
    }
    if latest and goal and goal.target_weight_kg:
        context["to_go_kg"] = round(latest.weight_kg - goal.target_weight_kg, 1)
    if goal:
        # Today isn't finished, so it would look too low: judge and draw FULL days only.
        # One extra day at the front, so the first drawn day still knows what came before it.
        full = services.calories_by_day(session, owner, end=today - timedelta(days=1), days=CHART_DAYS + 1)
        daily = full[1:]
        carries = (
            carryover.carryovers_for_days(goal.calories, [kcal for _, kcal in full], carryover.safe_floor(goal))
            if not goal.is_sample and carryover.carryover_enabled(session, owner) else None
        )
        context["assessment"] = progress.assess(
            goal.calories,
            daily[-VERDICT_DAYS:],  # the verdict judges against the BASE target: paying yesterday back mustn't hide it
            direction=progress.goal_direction(goal.weight_kg, goal.target_weight_kg),
            maintenance_kcal=progress.maintenance_estimate(goal, latest.weight_kg if latest else None),
        )
        context["calorie_chart"] = charts.calorie_chart(daily, goal.calories, carries)
        context["daily"] = daily  # also rendered as a table for screen readers
    return templates.TemplateResponse(request, "progress.html", context, status_code=status)


@router.get("/progress", response_class=HTMLResponse)
def progress_page(
    request: Request,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    return _page(request, user, session, settings)


@router.post("/weight")
def add_weight(
    request: Request,
    weight_kg: str = Form(""),
    day: str = Form(""),
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    today = settings.today()
    try:
        kg = weights.parse_weight(weight_kg)
        weigh_day = _parse_day(day, today)
    except ValueError as exc:
        # Keep what they typed, so a typo doesn't mean retyping everything.
        return _page(request, user, session, settings, error=str(exc),
                     entered={"weight_kg": weight_kg, "day": day}, status=400)
    weights.save_weight(session, user.owner, weigh_day, kg)
    return RedirectResponse("/progress", status_code=303)


@router.post("/weight/{entry_id}/delete")
def remove_weight(entry_id: int, user: User = Depends(current_user), session: Session = Depends(get_db)):
    weights.delete_weight(session, user.owner, entry_id)
    return RedirectResponse("/progress", status_code=303)


def _parse_day(text: str, today: date) -> date:
    try:
        day = date.fromisoformat(text) if text else today
    except ValueError:
        raise ValueError("That date isn't valid.") from None
    if day > today:
        raise ValueError("You can't log a weight in the future.")
    return day
