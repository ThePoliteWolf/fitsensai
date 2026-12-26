"""The signed-in person's latest spoken reply, as MP3 (see talk_back)."""

import re

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse, Response

from app import speech
from app.config import Settings
from app.deps import current_user, get_ai_limiter, get_settings, get_talk_back
from app.models import User
from app.ratelimit import RateLimiter
from app.talk_back import Replies

router = APIRouter(dependencies=[Depends(current_user)])
CLIP_BROWSER_CACHE = "private, max-age=3600"  # each reply has its own URL and never changes
BYTE_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


@router.get("/talk-back/{token}")
def talk_back_audio(
    token: str,
    user: User = Depends(current_user),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_ai_limiter),
    replies: Replies = Depends(get_talk_back),
    range_header: str | None = Header(None, alias="Range"),
):
    """The reply is made on the first request and kept, so Safari's follow-up range requests and replays are free."""
    reply = replies.get(user.owner, token)
    if reply is None:
        return JSONResponse({"error": "That reply isn't available any more."}, status_code=404)
    with reply.lock:  # Safari asks for several byte ranges at once; only the first may call Sarvam
        if reply.audio is None:
            if denied := limiter.try_acquire(f"talk-back:{user.owner}"):
                own_limit = f"You’ve reached the hourly limit for spoken replies. Try again in {denied.wait_text}."
                return JSONResponse(
                    {"error": denied.explain(own_limit)}, status_code=429, headers={"Retry-After": str(denied.seconds)})
            try:
                reply.audio = speech.speak(settings, reply.english, reply.language)
            except speech.SpeechError as exc:
                return JSONResponse({"error": str(exc)}, status_code=exc.status_code)
    return audio_response(reply.audio, range_header)


def byte_range(range_header: str | None, size: int) -> range | None:
    """The bytes a `Range: bytes=start-end` header asks for (empty if none exist), or None to send them all."""
    asked = BYTE_RANGE.fullmatch(range_header or "")
    if not asked or asked.groups() == ("", ""):  # several ranges are allowed to get the whole file instead
        return None
    first, last = asked.groups()
    if not first:  # "bytes=-500" means the last 500 bytes
        return range(max(size - int(last), 0), size)
    if last and int(last) < int(first):  # not a valid range, so it's ignored
        return None
    return range(int(first), min(int(last) + 1, size) if last else size)


def audio_response(clip: bytes, range_header: str | None) -> Response:
    """The MP3, or the part of it the browser asked for. Safari won't play audio without byte ranges."""
    headers = {"Cache-Control": CLIP_BROWSER_CACHE, "Accept-Ranges": "bytes"}
    wanted = byte_range(range_header, len(clip))
    if wanted is None:
        return Response(clip, media_type="audio/mpeg", headers=headers)
    if not wanted:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{len(clip)}"})
    headers["Content-Range"] = f"bytes {wanted.start}-{wanted.stop - 1}/{len(clip)}"
    return Response(clip[wanted.start:wanted.stop], status_code=206, media_type="audio/mpeg", headers=headers)
