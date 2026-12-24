"""Shared test data and helpers (fixtures live in conftest.py)."""

import re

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
