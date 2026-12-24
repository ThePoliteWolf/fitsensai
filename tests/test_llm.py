import httpx
import pytest

from app import llm
from app.config import Settings
from app.parser import ParseError

GOOD = {"candidates": [{"content": {"parts": [{"text": '{"items": []}'}]}}]}


def asker(**overrides):
    settings = Settings(gemini_api_key="k", gemini_model="m", _env_file=None, **overrides)
    return llm.make_gemini_asker(settings)


def respond_with(monkeypatch, *statuses):
    """Fake httpx.post: returns the given status codes in order. Returns the call log."""
    calls = []

    def fake_post(url, headers, json, timeout):
        status = statuses[min(len(calls), len(statuses) - 1)]
        calls.append(url)
        body = GOOD if status == 200 else {"error": {"message": "nope"}}
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    return calls


def test_success_returns_the_json_text(monkeypatch):
    respond_with(monkeypatch, 200)
    assert asker()("system", "2 eggs") == '{"items": []}'


def test_busy_503_is_retried_then_succeeds(monkeypatch):
    calls = respond_with(monkeypatch, 503, 503, 200)
    assert asker()("system", "2 eggs") == '{"items": []}'
    assert len(calls) == 3


def test_persistent_503_gives_a_friendly_message(monkeypatch):
    calls = respond_with(monkeypatch, 503)
    with pytest.raises(ParseError, match="busy"):
        asker()("system", "2 eggs")
    assert len(calls) == 1 + llm.RETRIES


def test_404_names_the_model_and_the_fix(monkeypatch):
    calls = respond_with(monkeypatch, 404)
    with pytest.raises(ParseError, match="GEMINI_MODEL"):
        asker()("system", "2 eggs")
    assert len(calls) == 1  # no pointless retries


def test_bad_key_is_explained(monkeypatch):
    respond_with(monkeypatch, 403)
    with pytest.raises(ParseError, match="GEMINI_API_KEY"):
        asker()("system", "2 eggs")


def test_rate_limit_message(monkeypatch):
    respond_with(monkeypatch, 429)
    with pytest.raises(ParseError, match="limit"):
        asker()("system", "2 eggs")


def test_network_failure_message(monkeypatch):
    def boom(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(llm.httpx, "post", boom)
    with pytest.raises(ParseError, match="reach Gemini"):
        asker()("system", "2 eggs")


def test_missing_key_is_explained():
    settings = Settings(gemini_api_key="", _env_file=None)
    with pytest.raises(ParseError, match="GEMINI_API_KEY"):
        llm.make_gemini_asker(settings)("system", "2 eggs")
