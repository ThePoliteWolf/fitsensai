"""Talk-back: after someone says what they ate, the app answers out loud in the language they spoke.

The review sheet is in English, so a person who spoke Gujarati may not be able to check it. The reply tells them, in
Gujarati, what the app understood and what that leaves for today, so they can catch a mistake by ear.

The words are the app's, never the model's: a fixed English sentence filled in with the estimate's own numbers. Sarvam
Translate only changes the language and Bulbul only reads it out (see speech.speak). Nobody can make it say anything else.
"""

import re
import secrets
import threading
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.languages import BY_SARVAM_CODE, ENGLISH, Language
from app.parser import ParsedItem

MIN_LANGUAGE_CONFIDENCE = 0.6  # below this, answering in English beats answering in the wrong language
SPOKEN_ITEMS = 4  # a longer list is hard to follow by ear
COUNTED_UNITS = {"piece", "pc", "item", "serving", "whole"}  # "2 roti", not "2 piece roti"
ASIDE = re.compile(r"\s*\([^)]*\)")  # "Dahi (plain curd)" reads better as "Dahi"


def reply_language(code: str | None, confidence: float | None) -> Language:
    """The language to answer in: the one Saaras heard, if Bulbul speaks it and Saaras is sure. Otherwise English."""
    language = BY_SARVAM_CODE.get(code or "")
    if language is None or (confidence is not None and confidence < MIN_LANGUAGE_CONFIDENCE):
        return ENGLISH
    return language


def _amount(item: ParsedItem) -> str:
    unit = "" if item.unit.lower() in COUNTED_UNITS else f" {item.unit}"
    return f"{item.quantity:g}{unit} {ASIDE.sub('', item.name)}"


def _spoken_list(phrases: Sequence[str]) -> str:
    if len(phrases) > SPOKEN_ITEMS:
        shown, hidden = phrases[:SPOKEN_ITEMS - 1], len(phrases) - SPOKEN_ITEMS + 1
        phrases = [*shown, f"{hidden} more items"]
    return phrases[0] if len(phrases) == 1 else f"{', '.join(phrases[:-1])} and {phrases[-1]}"


def describe(items: Sequence[ParsedItem], calories_left: float | None, *, sample: bool = False) -> str:
    """What the app says about an estimate, in English.

    `calories_left` is what today's target leaves once this meal is added (negative when it goes past the target), or
    None when there's no target to compare with. The tone follows the weekly recap: plain numbers, never a scolding.
    """
    total = round(sum(item.calories for item in items))
    sentences = [f"I heard {_spoken_list([_amount(item) for item in items])}.", f"That's about {total:,} calories."]
    if calories_left is not None:
        left = round(calories_left)
        if sample:
            if left == 0:
                sentences.append("That matches the sample target.")
            else:
                direction = "below" if left > 0 else "above"
                sentences.append(f"That puts the day's total {abs(left):,} calories {direction} the sample target.")
        elif left > 0:
            sentences.append(f"After this, you'll have {left:,} calories left today.")
        elif left == 0:
            sentences.append("That's exactly today's target.")
        else:
            sentences.append(f"This puts you {-left:,} calories over today's target.")
    sentences.append("If that's right, add it to your log.")
    return " ".join(sentences)


@dataclass
class Reply:
    """One person's latest reply. The audio is made the first time it's asked for, then kept for replays."""

    token: str  # part of the URL, so a newer reply never plays an older clip from the browser's cache
    english: str
    language: Language
    audio: bytes | None = None
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)


class Replies:
    """The latest reply for each person, and only the latest. Past `limit` people, whoever spoke longest ago is dropped."""

    def __init__(self, limit: int):
        self._limit = limit
        self._by_owner: OrderedDict[str, Reply] = OrderedDict()
        self._lock = threading.Lock()

    def add(self, owner: str, english: str, language: Language) -> Reply:
        reply = Reply(secrets.token_urlsafe(12), english, language)
        with self._lock:
            self._by_owner.pop(owner, None)
            self._by_owner[owner] = reply
            while len(self._by_owner) > self._limit:
                self._by_owner.popitem(last=False)
        return reply

    def get(self, owner: str, token: str) -> Reply | None:
        """`owner`'s reply, if `token` is still its latest. Nobody can fetch someone else's."""
        with self._lock:
            reply = self._by_owner.get(owner)
        return reply if reply is not None and secrets.compare_digest(reply.token.encode(), token.encode()) else None
