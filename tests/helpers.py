"""Shared test data and helpers (fixtures live in conftest.py)."""

import csv
import io
import json
import re
from html import unescape
from uuid import uuid4

EGG_JSON = (
    '{"items": [{"name": "Boiled egg", "quantity": 2, "unit": "piece", "grams": 100,'
    ' "calories": 155, "protein_g": 13, "carbs_g": 1, "fat_g": 11, "assumptions": "Large eggs."}]}'
)
HTMX = {"HX-Request": "true"}

# Anything playful the app says (roasts, recap lines) teases choices and effort, never weight or bodies,
# and never suggests not eating.
OFF_LIMITS = r"\b(mot[aie]|fat|weight|wazan|body|tummy|pet|belly|skip|starve|bhook[ah]|mat kha\w*|bhookha)\b"


def fake_llm(system_prompt: str, text: str) -> str:
    return EGG_JSON


def item_form(**overrides):
    """A submitted review-sheet row for 2 boiled eggs."""
    row = {
        "name": "Boiled egg", "quantity": "2", "unit": "piece", "grams": "100",
        "calories": "155", "protein_g": "13", "carbs_g": "1", "fat_g": "11",
        "assumptions": "Large eggs.", "remember": "0",
        "day": "2026-01-05", "raw_text": "2 eggs",
    }
    return {**row, **overrides}


def switch_state(html: str, title: str) -> str | None:
    """'true' / 'false' for the on/off toggle on the Account page called `title` (None if there isn't one)."""
    match = re.search(rf'role="switch"\s+aria-checked="(true|false)"\s+aria-label="{re.escape(title)}"', html)
    return match.group(1) if match else None


def workout(**fields):
    """A completed-workout body for POST /workouts/log: 2 x 10 dumbbell bench press in 30 minutes."""
    return {"name": "Chest day", "minutes": 30, "moves": [{"id": 75, "sets": 2, "reps": 10}],
            "token": str(uuid4()), **fields}


def saved_workout(browser, body, activity=None):
    """Log (or edit) a workout, then return it as the workout page sees it."""
    params = {"activity": activity} if activity else {}
    response = browser.post("/workouts/log", params=params, json=body)
    response.raise_for_status()
    html = browser.get("/workouts", params={"activity": response.json()["id"]}).text
    return json.loads(unescape(html.split('data-initial="', 1)[1].split('"', 1)[0]))["log"]


def set_weight(browser, kg):
    day = browser.app.state.settings.today()
    browser.post("/weight", data={"day": day.isoformat(), "weight_kg": kg})


def rows_of(response) -> list[list[str]]:
    """The rows of a downloaded CSV export, header first."""
    return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
