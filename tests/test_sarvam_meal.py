import httpx
import pytest
from fastapi.testclient import TestClient

from app import llm
from app.config import Settings
from app.languages import INDIAN_LANGUAGES
from app.main import create_app
from app.parser import MEAL_TEXT_LIMIT, ParseError
from scripts.check_languages import SAMPLE_MEALS, describe
from tests.conftest import sign_in
from tests.helpers import EGG_JSON, HTMX, fake_llm, item_form


def sarvam_reply(content=EGG_JSON, finish_reason="stop"):
    return {"choices": [{"finish_reason": finish_reason, "message": {"content": content}}]}


def mock_post(monkeypatch, response):
    calls = []

    def post(url, *, headers, json, timeout):
        calls.append((url, headers, json, timeout))
        return response

    monkeypatch.setattr(llm.httpx, "post", post)
    return calls


@pytest.fixture
def sarvam_settings(settings):
    return settings.model_copy(update={"llm_provider": "sarvam", "sarvam_api_key": "test-key"})


def test_sarvam_meal_reaches_editable_preview_and_respects_saved_correction(monkeypatch, sarvam_settings):
    calls = mock_post(monkeypatch, httpx.Response(200, json=sarvam_reply()))
    with TestClient(create_app(sarvam_settings), follow_redirects=False) as browser:
        sign_in(browser)
        first_day = "2026-01-05"
        meal = {"text": "दो boiled eggs", "day": first_day}
        preview = browser.post("/parse", data=meal, headers=HTMX)
        assert preview.status_code == 200
        assert "Review the macro estimates" in preview.text
        assert "Large eggs." in preview.text
        assert 'name="calories" value="155"' in preview.text
        assert "Boiled egg" not in browser.get(f"/?day={first_day}").text

        saved = item_form(raw_text=meal["text"], day=first_day, calories="170", remember="1")
        assert browser.post("/meals", data=saved, headers=HTMX).status_code == 204
        assert "Boiled egg" in browser.get(f"/?day={first_day}").text

        preview = browser.post("/parse", data={**meal, "day": "2026-01-06"}, headers=HTMX)
        assert 'name="calories" value="170"' in preview.text
        assert "Using your saved numbers." in preview.text
        assert "Boiled egg (piece)" in calls[1][2]["messages"][0]["content"]

    url, headers, payload, timeout = calls[0]
    assert url == "https://api.sarvam.ai/v2/chat/completions"
    assert headers == {"api-subscription-key": "test-key"}
    assert payload["model"] == "sarvam-105b"
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][1] == {"role": "user", "content": meal["text"]}
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["reasoning_effort"] == "none"
    assert payload["max_tokens"] > 0
    assert timeout > 0


@pytest.mark.parametrize(("status", "message"), [
    (401, "authentication failed"),
    (402, "needs more credits"),
    (403, "denied access"),
    (404, "SARVAM_MODEL"),
    (429, "rate limit"),
    (503, "busy"),
])
def test_sarvam_returns_helpful_errors_without_retry_or_key_exposure(
    monkeypatch, sarvam_settings, status, message,
):
    calls = mock_post(monkeypatch, httpx.Response(status, text="test-key in upstream error"))
    with pytest.raises(ParseError, match=message) as error:
        llm.make_sarvam_asker(sarvam_settings)("system", "2 eggs")
    assert "test-key" not in str(error.value)
    assert len(calls) == 1


@pytest.mark.parametrize(("body", "message"), [
    (None, "unreadable reply"),
    ({"choices": []}, "unreadable reply"),
    (sarvam_reply(None), "empty reply"),
    (sarvam_reply('{"items": [', "length"), "cut short"),
])
def test_sarvam_handles_bad_or_truncated_replies(monkeypatch, sarvam_settings, body, message):
    mock_post(monkeypatch, httpx.Response(200, json=body))
    with pytest.raises(ParseError, match=message):
        llm.make_sarvam_asker(sarvam_settings)("system", "2 eggs")


@pytest.mark.parametrize("content", ["not JSON", EGG_JSON.replace('"grams": 100', '"grams": 1e999')])
def test_invalid_meal_estimate_stays_out_of_the_review_sheet(monkeypatch, sarvam_settings, content):
    mock_post(monkeypatch, httpx.Response(200, json=sarvam_reply(content)))
    with TestClient(create_app(sarvam_settings), follow_redirects=False) as browser:
        sign_in(browser)
        response = browser.post("/parse", data={"text": "2 eggs", "day": "2026-01-05"}, headers=HTMX)
        assert response.headers["hx-retarget"] == "#parse-error"
        assert "Try rephrasing" in response.text


@pytest.mark.parametrize("exception", [httpx.ReadTimeout("timeout"), httpx.ConnectError("offline")])
def test_sarvam_handles_network_errors(monkeypatch, sarvam_settings, exception):
    def fail(*args, **kwargs):
        raise exception

    monkeypatch.setattr(llm.httpx, "post", fail)
    with pytest.raises(ParseError, match="took too long|reach Sarvam"):
        llm.make_sarvam_asker(sarvam_settings)("system", "2 eggs")


def test_missing_sarvam_key_skips_the_provider_request(monkeypatch, sarvam_settings):
    calls = mock_post(monkeypatch, httpx.Response(200, json=sarvam_reply()))
    settings = sarvam_settings.model_copy(update={"sarvam_api_key": " "})
    with pytest.raises(ParseError, match="SARVAM_API_KEY"):
        llm.make_meal_asker(settings)("system", "2 eggs")
    assert not calls


def test_long_meal_description_skips_the_provider_request(monkeypatch, sarvam_settings):
    calls = mock_post(monkeypatch, httpx.Response(200, json=sarvam_reply()))
    with TestClient(create_app(sarvam_settings), follow_redirects=False) as browser:
        sign_in(browser)
        response = browser.post("/parse", data={"text": "a" * (MEAL_TEXT_LIMIT + 1), "day": "2026-01-05"})
        assert response.headers["hx-retarget"] == "#parse-error"
        assert "2,000 characters" in response.text
    assert not calls


def test_gemini_selection_still_works(monkeypatch):
    response = httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": EGG_JSON}]}}]})
    calls = mock_post(monkeypatch, response)
    settings = Settings(llm_provider="gemini", gemini_api_key="test-gemini-key", _env_file=None)
    assert llm.make_meal_asker(settings)("system", "2 eggs") == EGG_JSON
    assert calls[0][0] == llm.GEMINI_URL.format(model=settings.gemini_model)


# --- Indian languages (live check: python -m scripts.check_languages) ---

def test_every_supported_language_has_a_sample_meal_and_is_listed_on_both_pages(client):
    assert set(SAMPLE_MEALS) == {language.name for language in INDIAN_LANGUAGES}
    sign_in_page = client.get("/login").text
    home = sign_in(client).get("/").text
    for language in INDIAN_LANGUAGES:
        named = f'<span lang="{language.html}">{language.native}</span>'
        assert named in sign_in_page and named in home, language.name
    assert "English or 10 Indian languages" in sign_in_page
    assert 'ਪੰਜਾਬੀ</span> or <span lang="or">ଓଡ଼ିଆ</span>.' in home  # reads as a sentence

@pytest.mark.parametrize("language, meal", SAMPLE_MEALS.items())
def test_a_meal_in_each_checked_language_reaches_sarvam_unchanged(monkeypatch, sarvam_settings, language, meal):
    calls = mock_post(monkeypatch, httpx.Response(200, json=sarvam_reply()))
    with TestClient(create_app(sarvam_settings), follow_redirects=False) as browser:
        sign_in(browser)
        assert browser.post("/parse", data={"text": meal, "day": "2026-01-05"}, headers=HTMX).status_code == 200
    system, user = calls[0][2]["messages"]
    assert user["content"] == meal
    assert language in system["content"]  # the prompt names it, so the model expects it


def test_the_language_check_reports_a_failed_language_and_carries_on():
    def broken(system_prompt, text):
        raise ParseError("Sarvam returned an error. Try again.")

    assert describe("anything", broken) == (False, "FAILED: Sarvam returned an error. Try again.")
    assert describe("2 eggs", fake_llm) == (True, "2 piece Boiled egg (155 kcal)")
