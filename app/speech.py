"""English text, spoken in any supported language: Sarvam Translate writes it in that language, Bulbul speaks it.

Callers decide what may be said. Never pass text a person typed: that would make FitSensAI a free text-to-speech service.
"""

import base64
import logging
import re

import httpx

from app.config import Settings
from app.languages import ENGLISH, Language
from app.llm import SARVAM_ERRORS, SarvamSpeechError

SARVAM_TRANSLATE_URL = "https://api.sarvam.ai/translate"
SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
TRANSLATE_MODEL = "sarvam-translate:v1"  # writes in the language's own script; mayura's colloquial modes mix in English
TTS_MODEL = "bulbul:v4-flash"
TIMEOUT_SECONDS = 30
# Account and service problems read the same as for meal estimates. Request problems (400, 404, 413) don't.
ERRORS = {status: SARVAM_ERRORS[status] for status in (401, 402, 403, 429, 500, 502, 503)}

# Short forms a voice would read letter by letter ("60 g" as "60 gee").
SPOKEN_FORMS = (
    (re.compile(r"(\d) g\b"), r"\1 grams"),
    (re.compile(r"(\d) ml\b"), r"\1 millilitres"),
    (re.compile(r"\btsp\b"), "teaspoon"),
    (re.compile(r"\btbsp\b"), "tablespoon"),
)

logger = logging.getLogger("uvicorn.error")


class SpeechError(SarvamSpeechError):
    """Sarvam Translate or Bulbul couldn't produce a clip."""


def speakable(text: str) -> str:
    """`text` with the short forms spelled out, the way a person would say it."""
    for short_form, spoken in SPOKEN_FORMS:
        text = short_form.sub(spoken, text)
    return text


def _post(settings: Settings, url: str, body: dict, service: str) -> dict:
    api_key = settings.sarvam_api_key.strip()
    if not api_key:
        raise SpeechError("Spoken replies are unavailable because Sarvam isn't configured.", 503)
    try:
        response = httpx.post(url, headers={"api-subscription-key": api_key}, json=body, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException as exc:
        raise SpeechError(f"{service} took too long. Try again in a moment.", 504) from exc
    except httpx.RequestError as exc:
        raise SpeechError(f"Couldn't reach {service}. Try again in a moment.", 503) from exc
    if response.status_code != 200:
        status = response.status_code
        logger.warning("%s failed with HTTP %d", service, status)
        raise SpeechError(ERRORS.get(status, f"{service} returned an error. Try again."), status if status in {429, 503} else 502)
    try:
        reply = response.json()
    except ValueError:
        reply = None
    if not isinstance(reply, dict):
        raise SpeechError(f"{service} sent back an unreadable reply. Try again.")
    return reply


def translate(settings: Settings, text: str, language: Language) -> str:
    body = {
        "input": text,
        "source_language_code": ENGLISH.sarvam,
        "target_language_code": language.sarvam,
        "model": TRANSLATE_MODEL,
    }
    translated = _post(settings, SARVAM_TRANSLATE_URL, body, "Sarvam Translate").get("translated_text")
    if not isinstance(translated, str) or not translated.strip():
        raise SpeechError("Sarvam Translate sent back an empty reply. Try again.")
    return translated.strip()


def synthesize(settings: Settings, text: str, language: Language) -> bytes:
    """MP3 audio of `text`, about a third of the size of the WAV Bulbul sends by default."""
    body = {"text": text, "target_language_code": language.sarvam, "model": TTS_MODEL, "output_audio_codec": "mp3"}
    reply = _post(settings, SARVAM_TTS_URL, body, "Bulbul")
    try:
        audio = base64.b64decode(reply["audios"][0], validate=True)
    except (KeyError, IndexError, TypeError, ValueError) as exc:  # a bad base64 string raises a ValueError
        raise SpeechError("Bulbul sent back unreadable audio. Try again.") from exc
    if not audio:
        raise SpeechError("Bulbul sent back empty audio. Try again.")
    return audio


def speak(settings: Settings, english: str, language: Language) -> bytes:
    """MP3 of `english` said in `language`. Two Sarvam calls, or one for English."""
    text = speakable(english)
    if language != ENGLISH:
        text = translate(settings, text, language)
    return synthesize(settings, text, language)
