"""Sends one sample meal in each Indian language FitSensAI supports to Sarvam 105B and prints what it would log.

The languages come from app/languages.py. Saaras hears more (22) when you speak.
Uses SARVAM_API_KEY from .env and makes ten small requests (a few paise in total).

Run from the project folder:  .venv/bin/python -m scripts.check_languages
It prints a Markdown table you can paste into the README or a progress update, and exits 1 if any language failed.
"""

import sys

from app.config import Settings
from app.languages import INDIAN_LANGUAGES, SAMPLE_MEALS
from app.llm import make_sarvam_asker
from app.parser import ParseError, parse_meal


def describe(meal: str, ask) -> tuple[bool, str]:
    try:
        items = parse_meal(meal, ask)
    except ParseError as error:
        return False, f"FAILED: {error}"
    if not items:
        return False, "FAILED: no food found"
    return True, ", ".join(f"{item.quantity:g} {item.unit} {item.name} ({item.calories:.0f} kcal)" for item in items)


def main() -> int:
    ask = make_sarvam_asker(Settings())
    print("| Language | Typed | Logged by FitSensAI |\n| --- | --- | --- |")
    all_ok = True
    for language in INDIAN_LANGUAGES:
        meal = SAMPLE_MEALS[language.name]
        ok, logged = describe(meal, ask)
        all_ok = all_ok and ok
        print(f"| {language.name} | {meal} | {logged} |", flush=True)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
