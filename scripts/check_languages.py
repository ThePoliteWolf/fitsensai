"""Sends one sample meal in each Indian language FitSensAI supports to Sarvam 105B and prints what it would log.

The languages come from app/languages.py. Saaras hears more (22) when you speak.
Uses SARVAM_API_KEY from .env and makes ten small requests (a few paise in total).

Run from the project folder:  .venv/bin/python -m scripts.check_languages
It prints a Markdown table you can paste into the README or a progress update, and exits 1 if any language failed.
"""

import sys

from app.config import Settings
from app.languages import INDIAN_LANGUAGES
from app.llm import make_sarvam_asker
from app.parser import ParseError, parse_meal

SAMPLE_MEALS = {  # one per language in app/languages.py (a test checks none is missing)
    "Hindi": "दो रोटी, एक कटोरी दाल और एक गिलास छाछ",
    "Bengali": "এক প্লেট ভাত, মাছের ঝোল আর একটা সেদ্ধ ডিম",
    "Tamil": "மூன்று இட்லி, ஒரு கிண்ணம் சாம்பார் மற்றும் தேங்காய் சட்னி",
    "Telugu": "రెండు దోశలు, అల్లం పచ్చడి మరియు ఒక కప్పు కాఫీ",
    "Kannada": "ಒಂದು ಪ್ಲೇಟ್ ಬಿಸಿಬೇಳೆಬಾತ್ ಮತ್ತು ಒಂದು ಲೋಟ ಮಜ್ಜಿಗೆ",
    "Malayalam": "രണ്ട് അപ്പവും ഒരു പാത്രം മുട്ടക്കറിയും",
    "Marathi": "एक प्लेट पोहे आणि एक कप चहा",
    "Gujarati": "બે થેપલા, એક વાટકી દહીં અને એક કપ ચા",
    "Punjabi": "ਦੋ ਆਲੂ ਪਰਾਠੇ ਅਤੇ ਇੱਕ ਗਲਾਸ ਲੱਸੀ",
    "Odia": "ଗୋଟିଏ ପ୍ଲେଟ ପଖାଳ ଭାତ ଓ ଆଳୁ ଭଜା",
}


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
