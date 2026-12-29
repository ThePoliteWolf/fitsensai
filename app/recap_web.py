"""The weekly recap page: the last 7 full days at a glance."""

from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app import recap, services, weights
from app.config import Settings
from app.deps import current_user, get_db, get_settings
from app.models import User
from app.templating import templates

router = APIRouter(dependencies=[Depends(current_user)])


@router.get("/recap", response_class=HTMLResponse)
def recap_page(
    request: Request,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    owner = user.owner
    goal = services.daily_goal(session, user)
    context = {"user": user, "goal": goal}
    if goal:
        end = settings.today() - timedelta(days=1)  # today isn't finished, so it would look too low
        days = services.totals_by_day(session, owner, end, recap.RECAP_DAYS)
        start = days[0][0]
        weigh_ins = [entry for entry in weights.weights_since(session, owner, start) if entry.day <= end]
        context["recap"] = recap.build_recap(goal, days, weigh_ins, services.calories_by_slot(session, owner, start, end))
    return templates.TemplateResponse(request, "recap.html", context)
