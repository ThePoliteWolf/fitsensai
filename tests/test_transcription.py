import httpx
import pytest

from app import llm
from app.ratelimit import RateLimiter


@pytest.mark.parametrize(
    ("content_type", "expected"),
    [("audio/webm;codecs=opus", "audio/webm"), ("audio/mp4;codecs=mp4a.40.2", "audio/mp4")],
)
def test_transcription_sends_browser_audio_with_base_mime_type(app, logged_in, monkeypatch, content_type, expected):
    app.state.settings.sarvam_api_key = "test-key"
    recording = ("meal.recording", b"test audio", content_type)

    def post(url, *, headers, data, files, timeout):
        assert url == llm.SARVAM_STT_URL
        assert headers["api-subscription-key"] == "test-key"
        assert data["model"] == "saaras:v4"
        assert files["file"] == (recording[0], recording[1], expected)
        return httpx.Response(200, json={"transcript": "  2 roti and dal  "})

    monkeypatch.setattr(llm.httpx, "post", post)
    response = logged_in.post("/transcribe", files={"audio": recording})
    assert response.status_code == 200
    assert response.json() == {"transcript": "2 roti and dal"}


def test_saaras_bad_request_returns_a_readable_error_without_a_transcript(app, logged_in, monkeypatch):
    app.state.settings.sarvam_api_key = "test-key"

    def reject(*args, **kwargs):
        return httpx.Response(400, text="Upstream error details")

    monkeypatch.setattr(llm.httpx, "post", reject)
    response = logged_in.post("/transcribe", files={"audio": ("meal.webm", b"bad audio", "audio/webm")})
    assert response.status_code == 400
    assert response.json() == {"error": "Saaras couldn't read that recording. Try recording again."}


def test_transcription_requires_sign_in(client):
    response = client.post("/transcribe", files={"audio": ("meal.webm", b"audio", "audio/webm")})
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_voice_rate_limit_preserves_the_meal_estimate_quota(app, logged_in, monkeypatch):
    app.state.settings.sarvam_api_key = "test-key"
    app.state.ai_limiter = RateLimiter(1)
    monkeypatch.setattr(
        llm.httpx, "post", lambda *args, **kwargs: httpx.Response(200, json={"transcript": "2 eggs"})
    )
    audio = {"audio": ("meal.webm", b"audio", "audio/webm")}
    assert logged_in.post("/transcribe", files=audio).status_code == 200
    limited = logged_in.post("/transcribe", files=audio)
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) > 0
    preview = logged_in.post("/parse", data={"text": "2 eggs", "day": "2026-01-05"})
    assert "Review the macro estimates" in preview.text
