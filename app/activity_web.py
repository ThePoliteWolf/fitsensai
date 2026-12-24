"""Adding and removing exercise sessions. Each reply is the refreshed Activity section, which HTMX swaps in place."""

from datetime import date

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app import activities
from app.config import Settings
from app.deps import current_user, get_db, get_settings
from app.models import User
from app.templating import templates

router = APIRouter(dependencies=[Depends(current_user)])


def _section(
    request: Request, session: Session, user: User, day: date,
    error: str | None = None, entered: dict[str, str] | None = None,
):
    context = {"activity": activities.day_summary(session, user.owner, day), "day": day, "error": error, "entered": entered}
    return templates.TemplateResponse(request, "_activity.html", context)


@router.post("/activities", response_class=HTMLResponse)
def add_activity(
    request: Request,
    day: date = Form(),
    kind: str = Form(""),
    minutes: str = Form(""),
    calories: str = Form(""),
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    entered = {"kind": kind, "minutes": minutes, "calories": calories}
    try:
        if day > settings.today():
            raise ValueError("You can't log exercise in the future.")
        new = activities.build_activity(kind, minutes, calories, activities.body_weight(session, user.owner))
    except ValueError as exc:
        # Errors reply with 200 on purpose: HTMX doesn't swap 4xx responses, and the form must show the message.
        return _section(request, session, user, day, error=str(exc), entered=entered)
    activities.save_activity(session, user.owner, day, new)
    return _section(request, session, user, day)


@router.post("/activities/{activity_id}/delete", response_class=HTMLResponse)
def remove_activity(
    request: Request,
    activity_id: int,
    day: date = Form(),
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
):
    activities.delete_activity(session, user.owner, activity_id)
    return _section(request, session, user, day)
