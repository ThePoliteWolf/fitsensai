from datetime import datetime
from pathlib import Path

from fastapi.templating import Jinja2Templates

from app.activities import ACTIVITY_TYPES
from app.languages import INDIAN_LANGUAGES
from app.meal_slots import SLOTS
from app.parser import gram_weight
from app.progress import describe_weekly
from app.timeutil import to_local

BASE_DIR = Path(__file__).parent

# One place for macro colours/labels so the ring, tiles, chips and review sheet always agree.
MACROS = {
    "protein_g": {
        "label": "Protein", "short": "P", "icon": "workout",
        "chip": "bg-sky-100 text-sky-700 dark:bg-sky-500/20 dark:text-sky-300",
        "bar": "bg-sky-500",
    },
    "carbs_g": {
        "label": "Carbs", "short": "C", "icon": "grain",
        "chip": "bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300",
        "bar": "bg-amber-500",
    },
    "fat_g": {
        "label": "Fat", "short": "F", "icon": "drop",
        "chip": "bg-rose-100 text-rose-700 dark:bg-rose-500/20 dark:text-rose-300",
        "bar": "bg-rose-500",
    },
}


def num(value: float, decimals: int = 1) -> str:
    """12.0 -> '12', 12.345 -> '12.3', 120 -> '120'. Keeps the UI free of trailing zeros."""
    text = f"{value:.{decimals}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def macro_grams(value: float) -> str:
    """Match macroGrams in app.js. Keep small amounts visible in compact labels."""
    if 0 < value < 0.01:
        return "<0.01"
    return num(value, 2 if value < 1 else 1)


def portion(quantity: float, unit: str, grams: float) -> str:
    """Also format meals and saved portions from before gram normalization."""
    weight = gram_weight(quantity, unit, grams)
    if weight is not None:
        return f"{num(weight, 2)} g"
    separator = " × " if unit.lstrip()[:1].isdigit() else " "
    mass = f" · {num(grams, 2)} g" if grams else ""
    return f"{num(quantity, 2)}{separator}{unit}{mass}"


def kcal(value: float) -> str:
    """1234.6 -> '1,235'."""
    return f"{round(value):,}"


def kg(value: float) -> str:
    """Body weights always show one decimal, so a list reads 80.2, 81.0, 79.8 and not 80.2, 81, 79.8."""
    return f"{value:.1f}"


def percent(value: float, target: float) -> int:
    return 0 if not target else min(100, round(value / target * 100))


def clock(moment: datetime, timezone: str) -> str:
    """Time of day in the user's timezone, e.g. '8:42 am'."""
    return to_local(moment, timezone).strftime("%I:%M %p").lstrip("0").lower()


def asset(path: str) -> str:
    """URL of a file in /static that changes whenever the file does (`/static/app.css?v=1765880000000000000`).

    Static files are served without a Cache-Control header, so browsers guess how long to keep them, sometimes
    for days. A new page asking for an old cached app.css (which lacks the new `--brand-*` colours) renders as an
    invisible mess. A different URL for a changed file means the browser can never reuse a stale copy.
    """
    return f"/static/{path}?v={(BASE_DIR / 'static' / path).stat().st_mtime_ns}"


def model_labels(request) -> dict[str, str]:
    """Keep public labels in sync with the configured providers, including Gemini meal estimates."""
    settings = request.app.state.settings
    sarvam = "Sarvam 105B" if settings.sarvam_model == "sarvam-105b" else "Sarvam AI"
    return {
        "sarvam_model": sarvam,
        "meal_model": sarvam if settings.llm_provider == "sarvam" else "Gemini",
        "voice_model": "Saaras v4" if settings.sarvam_stt_model == "saaras:v4" else "Saaras",
    }


templates = Jinja2Templates(directory=BASE_DIR / "templates", context_processors=[model_labels])
templates.env.filters.update(num=num, macro_grams=macro_grams, kcal=kcal, kg=kg, clock=clock, weekly_change=describe_weekly)
templates.env.globals.update(
    percent=percent, portion=portion, MACROS=MACROS, ACTIVITY_TYPES=ACTIVITY_TYPES, MEAL_SLOTS=SLOTS, asset=asset,
    INDIAN_LANGUAGES=INDIAN_LANGUAGES)
