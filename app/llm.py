"""HTTP clients for the meal parsing providers."""

import logging
import time
from dataclasses import dataclass

import httpx

from app.config import Settings
from app.parser import AskLLM, ParseError

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SARVAM_CHAT_URL = "https://api.sarvam.ai/v2/chat/completions"
SARVAM_STT_URL = "https://api.sarvam.ai/speech-to-text"
TIMEOUT_SECONDS = 30
RETRYABLE_STATUSES = {500, 503}
RETRIES = 2
RETRY_DELAY_SECONDS = 1.5

_NUMBER = {"type": "NUMBER"}
_STRING = {"type": "STRING"}
RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "items": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": _STRING,
                    "quantity": _NUMBER,
                    "unit": _STRING,
                    "grams": _NUMBER,
                    "calories": _NUMBER,
                    "protein_g": _NUMBER,
                    "carbs_g": _NUMBER,
                    "fat_g": _NUMBER,
                    "assumptions": _STRING,
                },
                "required": [
                    "name", "quantity", "unit", "grams",
                    "calories", "protein_g", "carbs_g", "fat_g", "assumptions",
                ],
            },
        }
    },
    "required": ["items"],
}


def _friendly_error(status: int, model: str) -> str:
    if status in (400, 401, 403):
        return "Gemini rejected the request. Check that GEMINI_API_KEY in .env is correct."
    if status == 404:
        return f"Gemini model '{model}' isn't available. Change GEMINI_MODEL in .env."
    if status == 429:
        return "Gemini free-tier limit reached. Try again in a minute."
    if status in RETRYABLE_STATUSES:
        return "Gemini is busy right now. Try again in a few seconds."
    return f"Gemini returned an error ({status})."


def _post_with_retries(url: str, headers: dict, body: dict) -> httpx.Response:
    """Free-tier Gemini often answers 503 'high demand' for a moment. Retry briefly."""
    response = httpx.post(url, headers=headers, json=body, timeout=TIMEOUT_SECONDS)
    for _ in range(RETRIES):
        if response.status_code not in RETRYABLE_STATUSES:
            break
        time.sleep(RETRY_DELAY_SECONDS)
        response = httpx.post(url, headers=headers, json=body, timeout=TIMEOUT_SECONDS)
    return response


def make_gemini_asker(settings: Settings):
    """Returns an `ask_llm(system_prompt, user_text) -> json_text` function."""

    def ask(system_prompt: str, user_text: str) -> str:
        if not settings.gemini_api_key:
            raise ParseError("GEMINI_API_KEY is not set. Add it to your .env file.")
        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_text}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
                "responseSchema": RESPONSE_SCHEMA,
            },
        }
        url = GEMINI_URL.format(model=settings.gemini_model)
        try:
            response = _post_with_retries(url, {"x-goog-api-key": settings.gemini_api_key}, body)
        except httpx.HTTPError as exc:
            raise ParseError("Couldn't reach Gemini. Check your connection and try again.") from exc
        if response.status_code != 200:
            raise ParseError(_friendly_error(response.status_code, settings.gemini_model))
        try:
            return response.json()["candidates"][0]["content"]["parts"][0]["text"]
        except (ValueError, KeyError, IndexError) as exc:
            raise ParseError("Gemini sent back an empty answer. Try rephrasing.") from exc

    return ask


SARVAM_ERRORS = {
    400: "Sarvam couldn't process the meal request. Try a simpler description.",
    401: "Sarvam authentication failed. Check the configured API key.",
    402: "The Sarvam account needs more credits. Check its balance in Indus.",
    403: "Sarvam denied access. Check the API key and its model access in Indus.",
    404: "The selected Sarvam model isn't available. Check SARVAM_MODEL.",
    413: "The meal description is too large for Sarvam. Try logging it in smaller parts.",
    429: "Sarvam's rate limit was reached. Try again in a minute.",
    500: "Sarvam had a server error. Try again in a moment.",
    502: "Sarvam is temporarily unavailable. Try again in a moment.",
    503: "Sarvam is busy right now. Try again in a moment.",
}


def make_sarvam_asker(settings: Settings) -> AskLLM:
    def ask(system_prompt: str, user_text: str) -> str:
        api_key = settings.sarvam_api_key.strip()
        if not api_key:
            raise ParseError("Sarvam isn't configured yet. Set SARVAM_API_KEY and restart the app.")

        body = {
            "model": settings.sarvam_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text},
            ],
            "response_format": {"type": "json_object"},
            "reasoning_effort": "none",
            "temperature": 0.2,
            "max_tokens": 2048,
        }
        try:
            # A timed-out request might still have used credits. Let the user decide when to retry.
            response = httpx.post(
                SARVAM_CHAT_URL,
                headers={"api-subscription-key": api_key},
                json=body,
                timeout=TIMEOUT_SECONDS,
            )
        except httpx.TimeoutException as exc:
            raise ParseError("Sarvam took too long to respond. Try again in a moment.") from exc
        except httpx.RequestError as exc:
            raise ParseError("Couldn't reach Sarvam. Check your connection and try again.") from exc

        if response.status_code != 200:
            raise ParseError(SARVAM_ERRORS.get(response.status_code, "Sarvam returned an error. Try again."))
        try:
            choice = response.json()["choices"][0]
            finish_reason = choice["finish_reason"]
            content = choice["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ParseError("Sarvam sent back an unreadable reply. Try rephrasing.") from exc
        if finish_reason == "length":
            raise ParseError("Sarvam's reply was cut short. Try logging the meal in smaller parts.")
        if not isinstance(content, str) or not content.strip():
            raise ParseError("Sarvam sent back an empty reply. Try rephrasing.")
        return content

    return ask


def make_meal_asker(settings: Settings) -> AskLLM:
    if settings.llm_provider == "sarvam":
        return make_sarvam_asker(settings)
    return make_gemini_asker(settings)


class SarvamSpeechError(Exception):
    """A Sarvam speech call failed. `str(error)` is safe to show people; `status_code` is what the app answers with."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class TranscriptionError(SarvamSpeechError):
    """Saaras couldn't turn a recording into text."""


@dataclass(frozen=True)
class Transcript:
    """What Saaras heard, in the speaker's own script, and the language it thinks they spoke."""

    text: str
    language_code: str | None = None  # a Sarvam code such as "gu-IN"; Saaras knows more languages than Bulbul speaks
    language_confidence: float | None = None  # 0 to 1


def transcribe_with_sarvam(settings: Settings, audio: bytes, filename: str, content_type: str) -> Transcript:
    """Transcribe one short browser recording with Saaras."""
    api_key = settings.sarvam_api_key.strip()
    if not api_key:
        raise TranscriptionError("Voice logging is unavailable because Sarvam isn't configured.", 503)
    # MediaRecorder may append codec parameters. Saaras checks the exact MIME type.
    media_type = content_type.partition(";")[0].strip().lower()
    try:
        response = httpx.post(
            SARVAM_STT_URL,
            headers={"api-subscription-key": api_key},
            data={"model": settings.sarvam_stt_model, "mode": "transcribe", "language_code": "unknown"},
            files={"file": (filename, audio, media_type or "application/octet-stream")},
            timeout=45,
        )
    except httpx.TimeoutException as exc:
        raise TranscriptionError("Transcription took too long. Try recording again.", 504) from exc
    except httpx.RequestError as exc:
        raise TranscriptionError("Couldn't reach Saaras. Try again in a moment.", 503) from exc
    if response.status_code != 200:
        logging.getLogger("uvicorn.error").warning(
            "Saaras transcription failed with HTTP %d (audio type %r, %d bytes)",
            response.status_code, media_type[:80], len(audio),
        )
        messages = {
            400: "Saaras couldn't read that recording. Try recording again.",
            401: "Sarvam authentication failed. Check the configured API key.",
            402: "The Sarvam account needs more credits. Check its balance in Indus.",
            403: "Sarvam denied access. Check the API key and Saaras model access in Indus.",
            413: "That recording is too large. Try a shorter recording.",
            429: "Sarvam's rate limit was reached. Try again in a minute.",
            503: "Saaras is temporarily unavailable. Try again in a moment.",
        }
        status = response.status_code
        message = messages.get(status, "Saaras returned an error. Try recording again.")
        raise TranscriptionError(message, status if status in {400, 413, 429, 503} else 502)
    try:
        reply = response.json()
        transcript = reply["transcript"]
    except (ValueError, KeyError, TypeError) as exc:
        raise TranscriptionError("Saaras sent back an unreadable reply. Try recording again.") from exc
    if not isinstance(transcript, str) or not transcript.strip():
        raise TranscriptionError("I couldn't hear any words. Try recording again.", 422)
    code, confidence = reply.get("language_code"), reply.get("language_probability")
    return Transcript(
        transcript.strip(),
        code if isinstance(code, str) else None,
        float(confidence) if isinstance(confidence, int | float) and not isinstance(confidence, bool) else None,
    )
