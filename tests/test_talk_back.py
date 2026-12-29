"""Talk-back: a spoken meal gets a spoken answer in the same language (talk_back.py and talk_back_web.py)."""

import base64
import re
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app import speech, talk_back, talk_back_web
from app.languages import BY_SARVAM_CODE, ENGLISH
from app.main import create_app
from app.parser import ParsedItem
from app.ratelimit import RateLimiter
from tests.conftest import sign_in
from tests.helpers import fake_llm, item_form

MP3 = b"ID3 pretend mp3"
GUJARATI = "મેં 2 બાફેલા ઈંડા સાંભળ્યા. લગભગ 155 કેલરી."
GUJARATI_LANGUAGE = BY_SARVAM_CODE["gu-IN"]
EGGS_REPLY = "I heard 2 Boiled egg. That's about 155 calories. If that's right, add it to your log."  # see helpers.EGG_JSON


def food(name: str, quantity: float, unit: str, calories: float) -> ParsedItem:
    return ParsedItem(name=name, quantity=quantity, unit=unit, grams=100, calories=calories,
                      protein_g=5, carbs_g=10, fat_g=3)


def sarvam(monkeypatch, replies=None):
    """Answers Sarvam calls by URL (default: a Gujarati translation and an MP3) and records each request body."""
    replies = {
        speech.SARVAM_TRANSLATE_URL: httpx.Response(200, json={"translated_text": GUJARATI}),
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
def keyed_app(settings):
    return create_app(settings.model_copy(update={"sarvam_api_key": "test-key"}), fake_llm)


@pytest.fixture
def browser(keyed_app):
    with TestClient(keyed_app, follow_redirects=False) as client:
        yield sign_in(client)


@pytest.fixture
def today(keyed_app):
    return keyed_app.state.settings.today()


def estimate(browser, day, reply_language="gu-IN") -> str:
    """The review sheet for "2 eggs" (helpers.fake_llm), as the composer sends it after a recording."""
    response = browser.post("/parse", data={"text": "2 eggs", "day": day.isoformat(), "reply_language": reply_language})
    assert response.status_code == 200
    return response.text


def reply_url(sheet: str) -> str:
    return re.search(r'data-talk-back="(/talk-back/[\w-]+)"', sheet).group(1)


# --- what it says ----------------------------------------------------------------------------------

def test_the_reply_says_what_was_heard_and_what_today_has_left():
    meal = [food("Thepla", 2, "piece", 360), food("Dahi (plain curd)", 1, "katori", 100), food("Tea", 1, "cup", 135)]
    assert talk_back.describe(meal, 1105) == (
        "I heard 2 Thepla, 1 katori Dahi and 1 cup Tea. That's about 595 calories. "
        "After this, you'll have 1,105 calories left today. If that's right, add it to your log.")


@pytest.mark.parametrize("left, sentence", [
    (-150.4, "This puts you 150 calories over today's target."),
    (0.4, "That's exactly today's target."),
    (1.6, "After this, you'll have 2 calories left today."),
])
def test_going_past_the_target_is_said_plainly_without_a_scolding(left, sentence):
    words = talk_back.describe([food("Dosa", 1.5, "piece", 250)], left)
    assert sentence in words
    assert words.startswith("I heard 1.5 Dosa. That's about 250 calories.")


def test_without_a_target_the_reply_skips_what_is_left():
    assert talk_back.describe([food("Rice", 1, "plate", 340)], None) == (
        "I heard 1 plate Rice. That's about 340 calories. If that's right, add it to your log.")


def test_a_long_meal_is_shortened_so_it_can_be_followed_by_ear():
    meal = [food(name, 1, "katori", 100) for name in ("Dal", "Rice", "Sabzi", "Raita", "Salad", "Papad")]
    assert talk_back.describe(meal, None).startswith(
        "I heard 1 katori Dal, 1 katori Rice, 1 katori Sabzi and 3 more items. That's about 600 calories.")


def test_short_forms_are_spelled_out_before_they_are_spoken():
    assert speech.speakable("150 g curd, 1 tsp ghee, 200 ml chaas and 1 tbsp oil") == (
        "150 grams curd, 1 teaspoon ghee, 200 millilitres chaas and 1 tablespoon oil")


# --- who gets which reply ----------------------------------------------------------------------------

def test_each_person_keeps_only_their_latest_reply_and_the_oldest_people_drop_off():
    replies = talk_back.Replies(limit=2)
    first = replies.add("asha", "First", ENGLISH)
    latest = replies.add("asha", "Latest", ENGLISH)
    assert replies.get("asha", first.token) is None  # replaced
    assert replies.get("asha", latest.token) is latest
    assert replies.get("ravi", latest.token) is None  # nobody can fetch someone else's
    assert replies.get("asha", "ઉ-not-ascii") is None  # odd tokens are just wrong, not a crash
    replies.add("ravi", "Ravi's", ENGLISH)
    replies.add("meena", "Meena's", ENGLISH)
    assert replies.get("asha", latest.token) is None  # three people, room for two: Asha spoke longest ago


# --- the review sheet ------------------------------------------------------------------------------

def test_a_spoken_meal_comes_back_with_a_reply_to_hear(browser, today):
    sheet = estimate(browser, today)
    assert re.search(r'<button type="button" class="btn-secondary min-h-11" data-talk-back="/talk-back/[\w-]{16}" '
                     r'aria-describedby="talk-back-status">', sheet)
    assert 'id="talk-back-status" role="status"' in sheet
    assert re.search(r'<span data-reply-play [^>]*>.*?Hear it</span>', sheet, re.S)
    assert re.search(r'<span data-reply-stop hidden [^>]*>.*?Stop audio</span>', sheet, re.S)


@pytest.mark.parametrize("reply_language", ["", "fr-FR", "gu", "unknown"])
def test_typed_meals_and_unknown_languages_get_no_spoken_reply(monkeypatch, browser, today, reply_language):
    calls = sarvam(monkeypatch)
    assert "data-talk-back" not in estimate(browser, today, reply_language)
    assert calls == []


def test_the_composer_carries_the_language_and_offers_a_switch(browser):
    home = browser.get("/").text
    assert '<input type="hidden" name="reply_language" value="" data-reply-language>' in home
    assert re.search(r'<label hidden data-talk-back-switch[^>]*>\s*<input type="checkbox" checked[^>]*'
                     r'data-talk-back-toggle>\s*Reply out loud', home)


# --- the audio ---------------------------------------------------------------------------------------

def test_the_reply_is_translated_then_spoken_once_and_kept_for_replays(monkeypatch, browser, today):
    calls = sarvam(monkeypatch)
    url = reply_url(estimate(browser, today))
    assert calls == []  # nothing is made until the browser asks for it
    clip = browser.get(url)
    assert clip.status_code == 200
    assert clip.content == MP3
    assert clip.headers["content-type"] == "audio/mpeg"
    assert clip.headers["cache-control"] == "private, max-age=3600"
    (translate_url, translate), (tts_url, tts) = calls
    assert translate_url == speech.SARVAM_TRANSLATE_URL
    assert translate == {"input": EGGS_REPLY, "source_language_code": "en-IN", "target_language_code": "gu-IN",
                         "model": "sarvam-translate:v1"}
    assert tts_url == speech.SARVAM_TTS_URL
    assert tts == {"text": GUJARATI, "target_language_code": "gu-IN", "model": "bulbul:v4-flash",
                   "output_audio_codec": "mp3"}
    assert browser.get(url).content == MP3
    assert len(calls) == 2  # the replay came from memory


def test_english_replies_are_spoken_without_a_translation(monkeypatch, browser, today):
    calls = sarvam(monkeypatch)
    assert browser.get(reply_url(estimate(browser, today, "en-IN"))).status_code == 200
    assert calls == [(speech.SARVAM_TTS_URL, {"text": EGGS_REPLY, "target_language_code": "en-IN",
                                              "model": "bulbul:v4-flash", "output_audio_codec": "mp3"})]


def test_what_is_left_matches_the_home_ring_including_yesterdays_carry_over(monkeypatch, browser, today):
    calls = sarvam(monkeypatch)
    browser.post("/goals/save", data={"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"})
    yesterday = (today - timedelta(days=1)).isoformat()
    assert browser.post("/meals", data=item_form(day=yesterday, calories="2200")).status_code == 204
    assert browser.post("/meals", data=item_form(day=today.isoformat())).status_code == 204
    browser.get(reply_url(estimate(browser, today)))
    # 2,000 goal - 200 carried over from yesterday - 155 already eaten - 155 for these eggs
    assert "After this, you'll have 1,490 calories left today." in calls[0][1]["input"]


def test_a_meal_for_an_earlier_day_says_nothing_about_today(monkeypatch, browser, today):
    calls = sarvam(monkeypatch)
    browser.post("/goals/save", data={"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"})
    browser.get(reply_url(estimate(browser, today - timedelta(days=1))))
    assert calls[0][1]["input"] == EGGS_REPLY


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
    assert talk_back_web.byte_range(asked, 10) == wanted


def test_safari_can_fetch_the_reply_in_parts_without_new_sarvam_calls(monkeypatch, browser, today):
    calls = sarvam(monkeypatch)
    url = reply_url(estimate(browser, today))
    part = browser.get(url, headers={"Range": "bytes=0-1"})
    assert part.status_code == 206
    assert part.content == MP3[:2]
    assert part.headers["content-range"] == f"bytes 0-1/{len(MP3)}"
    assert part.headers["accept-ranges"] == "bytes"
    assert browser.get(url, headers={"Range": "bytes=2-"}).content == MP3[2:]
    past_the_end = browser.get(url, headers={"Range": f"bytes={len(MP3)}-"})
    assert past_the_end.status_code == 416
    assert past_the_end.headers["content-range"] == f"bytes */{len(MP3)}"
    assert len(calls) == 2


def test_nobody_can_hear_someone_elses_reply(monkeypatch, keyed_app, browser, today):
    calls = sarvam(monkeypatch)
    url = reply_url(estimate(browser, today))
    with TestClient(keyed_app, follow_redirects=False) as stranger:
        response = sign_in(stranger, "someone@example.com").get(url)
    assert response.status_code == 404
    assert response.json() == {"error": "That reply isn't available any more."}
    assert calls == []


def test_an_older_reply_stops_working_once_there_is_a_newer_one(monkeypatch, browser, today):
    sarvam(monkeypatch)
    older = reply_url(estimate(browser, today))
    newer = reply_url(estimate(browser, today))
    assert browser.get(older).status_code == 404
    assert browser.get(newer).status_code == 200


def test_replies_need_sign_in(monkeypatch, client):
    calls = sarvam(monkeypatch)
    response = client.get("/talk-back/anything")
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert calls == []


def test_only_new_replies_count_toward_the_hourly_limit(monkeypatch, keyed_app, browser, today):
    sarvam(monkeypatch)
    used_up = RateLimiter(30, total_limit=1)
    assert used_up.try_acquire("everyone else") is None  # the app's shared hourly allowance, all gone
    url = reply_url(estimate(browser, today))
    assert browser.get(url).status_code == 200
    keyed_app.state.ai_limiter = used_up
    assert browser.get(url).status_code == 200  # a replay is free
    keyed_app.state.ai_limiter = RateLimiter(30)  # the next estimate is allowed...
    newer = reply_url(estimate(browser, today))
    keyed_app.state.ai_limiter = used_up  # ...but its reply can't be made this hour
    denied = browser.get(newer)
    assert denied.status_code == 429
    assert int(denied.headers["retry-after"]) > 0
    assert "Try again in" in denied.json()["error"]


@pytest.mark.parametrize("failing_url, reply, status, message", [
    (speech.SARVAM_TTS_URL, httpx.Response(402), 502, "needs more credits"),
    (speech.SARVAM_TTS_URL, httpx.Response(429), 429, "rate limit"),
    (speech.SARVAM_TTS_URL, httpx.Response(200, json={"audios": ["not base64!"]}), 502, "unreadable audio"),
    (speech.SARVAM_TRANSLATE_URL, httpx.Response(200, json={"translated_text": " "}), 502, "empty reply"),
    (speech.SARVAM_TRANSLATE_URL, httpx.Response(200, text="<html>"), 502, "unreadable reply"),
    (speech.SARVAM_TRANSLATE_URL, httpx.ReadTimeout("slow"), 504, "took too long"),
    (speech.SARVAM_TRANSLATE_URL, httpx.ConnectError("offline"), 503, "Couldn't reach Sarvam Translate"),
])
def test_sarvam_problems_are_explained_and_not_kept(monkeypatch, browser, today, failing_url, reply, status, message):
    sarvam(monkeypatch, {failing_url: reply})
    url = reply_url(estimate(browser, today))
    response = browser.get(url)
    assert response.status_code == status
    assert message in response.json()["error"]
    calls = sarvam(monkeypatch)  # Sarvam recovers: the next try really asks again
    assert browser.get(url).content == MP3
    assert len(calls) == 2


def test_replies_without_a_sarvam_key_say_so(monkeypatch, logged_in, app):
    calls = sarvam(monkeypatch)
    url = reply_url(estimate(logged_in, app.state.settings.today()))
    response = logged_in.get(url)
    assert response.status_code == 503
    assert "Sarvam isn't configured" in response.json()["error"]
    assert calls == []


def test_the_language_is_only_trusted_when_bulbul_speaks_it_and_saaras_is_sure():
    assert talk_back.reply_language("gu-IN", 1.0) == GUJARATI_LANGUAGE
    assert talk_back.reply_language("gu-IN", None) == GUJARATI_LANGUAGE
    assert talk_back.reply_language("gu-IN", talk_back.MIN_LANGUAGE_CONFIDENCE - 0.01) == ENGLISH
    assert talk_back.reply_language("ur-IN", 1.0) == ENGLISH
    assert talk_back.reply_language(None, None) == ENGLISH
