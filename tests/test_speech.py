"""The coach's Listen button: catalog meal ideas, translated by Sarvam Translate and spoken by Bulbul."""

import base64
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from app import coach_web, speech
from app.coach import MEALS, MEALS_BY_ID
from app.languages import SPOKEN
from app.main import create_app
from tests.conftest import sign_in
from tests.helpers import HTMX, fake_llm

MP3 = b"ID3 pretend mp3"
TAMIL = "மூங் தால் சில்லா. சுமார் 255 கலோரிகள்."


def sarvam(monkeypatch, replies=None):
    """Answers Sarvam calls by URL (default: a Tamil translation and an MP3) and records each request body."""
    replies = {
        speech.SARVAM_TRANSLATE_URL: httpx.Response(200, json={"translated_text": TAMIL}),
        speech.SARVAM_TTS_URL: httpx.Response(200, json={"audios": [base64.b64encode(MP3).decode()]}),
    } | (replies or {})
    calls = []

    def post(url, *, headers, json, timeout):
        assert headers == {"api-subscription-key": "test-key"}
        calls.append((url, json))
        reply = replies[url]
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(speech.httpx, "post", post)
    return calls


@pytest.fixture
def browser(settings):
    app = create_app(settings.model_copy(update={"sarvam_api_key": "test-key", "ai_lookups_per_hour": 2}), fake_llm)
    with TestClient(app, follow_redirects=False) as client:
        yield sign_in(client)


def test_the_coach_reads_portions_the_way_a_person_would_say_them():
    assert speech.describe(MEALS_BY_ID["moong-chilla"]) == (
        "Moong dal chilla. 2 small moong chillas made with 60 grams dry dal and 1 teaspoon oil. "
        "About 255 calories and 14 grams of protein.")
    assert "150 grams plain curd, with 25 grams roasted chana" in speech.describe(MEALS_BY_ID["curd-chana"])
    assert "one and a half katoris" in speech.describe(MEALS_BY_ID["egg-khichdi"])
    assert all(" g " not in speech.describe(meal) and "+" not in speech.describe(meal) for meal in MEALS)


def test_a_meal_idea_is_translated_then_spoken_and_kept_for_next_time(monkeypatch, browser):
    calls = sarvam(monkeypatch)
    clip = browser.get("/coach/listen/moong-chilla?lang=ta-IN")
    assert clip.status_code == 200
    assert clip.content == MP3
    assert clip.headers["content-type"] == "audio/mpeg"
    assert clip.headers["cache-control"] == "private, max-age=86400"
    (translate_url, translate), (tts_url, tts) = calls
    assert translate_url == speech.SARVAM_TRANSLATE_URL
    assert translate == {"input": speech.describe(MEALS_BY_ID["moong-chilla"]), "source_language_code": "en-IN",
                         "target_language_code": "ta-IN", "model": "sarvam-translate:v1"}
    assert tts_url == speech.SARVAM_TTS_URL
    assert tts == {"text": TAMIL, "target_language_code": "ta-IN", "model": "bulbul:v4-flash",
                   "output_audio_codec": "mp3"}

    assert browser.get("/coach/listen/moong-chilla?lang=ta-IN").content == MP3
    assert len(calls) == 2  # replayed from memory: no new Sarvam calls


def test_english_is_spoken_as_is_without_a_translation(monkeypatch, browser):
    calls = sarvam(monkeypatch)
    assert browser.get("/coach/listen/dal-rice").status_code == 200  # English unless asked otherwise
    assert calls == [(speech.SARVAM_TTS_URL, {"text": speech.describe(MEALS_BY_ID["dal-rice"]), "target_language_code": "en-IN",
                                               "model": "bulbul:v4-flash", "output_audio_codec": "mp3"})]


@pytest.mark.parametrize("asked, wanted", [
    (None, None),
    ("bytes=0-1", range(0, 2)),  # what Safari asks first
    ("bytes=4-", range(4, 10)),
    ("bytes=-3", range(7, 10)),
    ("bytes=-30", range(0, 10)),
    ("bytes=5-99", range(5, 10)),
    ("bytes=10-", range(10, 10)),  # past the end: nothing to send
    ("bytes=-0", range(10, 10)),
    ("bytes=5-2", None),  # not a valid range: send it all
    ("bytes=0-1,4-5", None),  # several ranges: send it all
    ("bytes=-", None),
    ("items=0-1", None),
])
def test_byte_ranges_follow_the_http_rules(asked, wanted):
    assert coach_web.byte_range(asked, 10) == wanted


def test_safari_can_fetch_a_clip_in_parts(monkeypatch, browser):
    sarvam(monkeypatch)
    part = browser.get("/coach/listen/moong-chilla", headers={"Range": "bytes=0-1"})
    assert part.status_code == 206
    assert part.content == MP3[:2]
    assert part.headers["content-range"] == f"bytes 0-1/{len(MP3)}"
    assert part.headers["accept-ranges"] == "bytes"
    assert browser.get("/coach/listen/moong-chilla", headers={"Range": "bytes=2-"}).content == MP3[2:]
    past_the_end = browser.get("/coach/listen/moong-chilla", headers={"Range": f"bytes={len(MP3)}-"})
    assert past_the_end.status_code == 416
    assert past_the_end.headers["content-range"] == f"bytes */{len(MP3)}"


@pytest.mark.parametrize("path", [
    "/coach/listen/not-a-meal?lang=ta-IN",
    "/coach/listen/moong-chilla?lang=fr-FR",
    "/coach/listen/moong-chilla?lang=ta",
])
def test_only_catalog_meals_in_supported_languages_can_be_spoken(monkeypatch, browser, path):
    calls = sarvam(monkeypatch)
    response = browser.get(path)
    assert response.status_code == 404
    assert response.json() == {"error": "That meal idea or language isn't available."}
    assert calls == []


def test_listening_needs_sign_in(monkeypatch, client):
    calls = sarvam(monkeypatch)
    response = client.get("/coach/listen/moong-chilla")
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert calls == []


def test_only_new_clips_count_toward_the_hourly_limit(monkeypatch, browser):
    sarvam(monkeypatch)
    assert browser.get("/coach/listen/dal-rice").status_code == 200
    assert browser.get("/coach/listen/egg-chaat").status_code == 200
    for _ in range(3):  # replays are free
        assert browser.get("/coach/listen/dal-rice").status_code == 200
    denied = browser.get("/coach/listen/rajma-rice")
    assert denied.status_code == 429
    assert "hourly limit for listening" in denied.json()["error"]
    assert int(denied.headers["retry-after"]) > 0


@pytest.mark.parametrize("failing_url, reply, status, message", [
    (speech.SARVAM_TTS_URL, httpx.Response(402), 502, "needs more credits"),
    (speech.SARVAM_TTS_URL, httpx.Response(429), 429, "rate limit"),
    (speech.SARVAM_TTS_URL, httpx.Response(200, json={"audios": ["not base64!"]}), 502, "unreadable audio"),
    (speech.SARVAM_TRANSLATE_URL, httpx.Response(200, json={"translated_text": " "}), 502, "empty reply"),
    (speech.SARVAM_TRANSLATE_URL, httpx.Response(200, text="<html>"), 502, "unreadable reply"),
    (speech.SARVAM_TRANSLATE_URL, httpx.ReadTimeout("slow"), 504, "took too long"),
    (speech.SARVAM_TRANSLATE_URL, httpx.ConnectError("offline"), 503, "Couldn't reach Sarvam Translate"),
])
def test_sarvam_problems_are_explained_and_not_kept(monkeypatch, browser, failing_url, reply, status, message):
    sarvam(monkeypatch, {failing_url: reply})
    response = browser.get("/coach/listen/moong-chilla?lang=ta-IN")
    assert response.status_code == status
    assert message in response.json()["error"]
    calls = sarvam(monkeypatch)  # Sarvam recovers: the next try really asks again
    assert browser.get("/coach/listen/moong-chilla?lang=ta-IN").content == MP3
    assert len(calls) == 2


def test_listening_without_a_sarvam_key_says_so(monkeypatch, logged_in):
    calls = sarvam(monkeypatch)
    response = logged_in.get("/coach/listen/moong-chilla")
    assert response.status_code == 503
    assert "Sarvam isn't configured" in response.json()["error"]
    assert calls == []


def test_meal_ideas_come_with_a_listen_button_in_every_language(app, logged_in):
    app.dependency_overrides[coach_web.get_coach_asker] = lambda: lambda *_: '{"meal_ids":["moong-chilla","dal-rice"]}'
    logged_in.post("/account/diet", data={"diet": "veg"})
    logged_in.post("/goals/save", data={"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"})
    panel = logged_in.post("/coach", headers=HTMX).text
    assert re.findall(r'data-meal-id="([^"]+)"', panel) == ["moong-chilla", "dal-rice"]
    assert 'data-listen aria-describedby="listen-status"' in panel
    assert '<label for="listen-language" class="label">Listen in</label>' in panel
    for language in SPOKEN:
        assert f'<option value="{language.sarvam}" lang="{language.html}">{language.native}</option>' in panel
    assert "data-listen" not in logged_in.get("/coach").text  # no ideas yet, nothing to read out
