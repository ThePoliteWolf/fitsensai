from typing import Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app import analytics, carryover, coach, exports, reactions, users
from app.config import Settings
from app.deps import current_user, get_db, get_settings
from app.models import User
from app.templating import templates

router = APIRouter(dependencies=[Depends(current_user)])

CONFIRM_WORD = "DELETE"


def _page(request: Request, session: Session, user: User, error: str | None = None, status_code: int = 200):
    context = {
        "user": user, "confirm_word": CONFIRM_WORD, "error": error,
        "guest_hours_left": users.guest_hours_left(get_settings(request), user),
        "is_admin": analytics.can_view(request, get_settings(request), user),
        "roast": reactions.roast_enabled(session, user.owner),
        "carryover": carryover.carryover_enabled(session, user.owner),
        "max_carryover_percent": round(carryover.MAX_CARRYOVER_SHARE * 100),
        "exports": exports.EXPORTS,
        "diet": coach.get_diet(session, user.owner),
        "diet_options": coach.DIET_LABELS.items(),
    }
    return templates.TemplateResponse(request, "account.html", context, status_code=status_code)


@router.get("/account", response_class=HTMLResponse)
def account_page(request: Request, user: User = Depends(current_user), session: Session = Depends(get_db)):
    return _page(request, session, user)


@router.get("/admin", response_class=HTMLResponse)
def admin_dashboard(
    request: Request,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if not analytics.can_view(request, settings, user):
        raise HTTPException(403, "Access denied")
    return templates.TemplateResponse(
        request, "admin.html", {"user": user, "stats": analytics.dashboard(session, settings)},
        headers={"Cache-Control": "private, no-store", "Vary": "Cookie"},
    )


@router.post("/account/roast")
def set_roast(on: str = Form(""), user: User = Depends(current_user), session: Session = Depends(get_db)):
    reactions.set_roast(session, user.owner, on == "1")
    return RedirectResponse("/account", status_code=303)


@router.post("/account/carryover")
def set_carryover(on: str = Form(""), user: User = Depends(current_user), session: Session = Depends(get_db)):
    carryover.set_carryover(session, user.owner, on == "1")
    return RedirectResponse("/account", status_code=303)


@router.post("/account/diet")
def set_diet(
    diet: coach.Diet = Form(),
    destination: Literal["account", "coach"] = Form("account"),
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
):
    coach.set_diet(session, user.owner, diet)
    return RedirectResponse(f"/{destination}", status_code=303)


@router.get("/account/export/{kind}.csv")
def export_csv(
    kind: str,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Download one of the person's own data files (see exports.EXPORTS)."""
    export = exports.EXPORTS.get(kind)
    if export is None:
        raise HTTPException(status_code=404)
    filename = f"fitsensai-{kind}-{settings.today().isoformat()}.csv"
    return Response(
        export.build(session, user.owner, settings.timezone),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},  # personal data
    )


@router.post("/account/delete")
def delete_account(
    request: Request,
    confirm: str = Form(""),
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
):
    """Permanently removes the signed-in person and everything they logged."""
    if confirm.strip().upper() != CONFIRM_WORD:
        return _page(request, session, user, error=f"Type {CONFIRM_WORD} to confirm.", status_code=400)
    users.delete_account(session, user)
    request.session.clear()
    request.session["notice"] = "Your account and all your data were deleted."
    return RedirectResponse("/login", status_code=303)
