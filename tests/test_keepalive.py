"""The keep-awake pinger: the loop itself, how it's wired into the app, and its settings."""

import asyncio
import logging
from pathlib import Path

import httpx
import yaml
from fastapi.testclient import TestClient

import app.keepalive as keepalive
from app.config import Settings
from app.main import create_app
from tests.helpers import fake_llm

URL = "https://macro-tracker.example.com/healthz"
RENDER_IDLE_LIMIT_MINUTES = 15


async def run_pinger(handler, *, interval=0.001, until_calls=3):
    """Run the real loop against a fake server until it has been asked `until_calls` times, then stop it."""
    calls: list[httpx.Request] = []
    enough = asyncio.Event()

    def record(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) >= until_calls:
            enough.set()
        return handler(len(calls), request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(record)) as client:
        task = asyncio.create_task(keepalive.keep_awake(URL, interval, client))
        await asyncio.wait_for(enough.wait(), timeout=5)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    return calls


def ok(_n, _request):
    return httpx.Response(200, json={"status": "ok"})


# --- the loop ---

def test_it_requests_the_health_url_again_and_again():
    calls = asyncio.run(run_pinger(ok, until_calls=3))
    assert [str(call.url) for call in calls[:3]] == [URL] * 3
    assert all(call.method == "GET" for call in calls)


def test_it_waits_before_the_first_ping_instead_of_pinging_on_startup():
    async def scenario():
        calls = []
        transport = httpx.MockTransport(lambda request: calls.append(request) or httpx.Response(200))
        async with httpx.AsyncClient(transport=transport) as client:
            task = asyncio.create_task(keepalive.keep_awake(URL, 3600, client))
            await asyncio.sleep(0.05)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        return calls

    assert asyncio.run(scenario()) == []


def test_a_network_error_is_logged_and_the_loop_carries_on(caplog):
    def flaky(n, _request):
        if n == 1:
            raise httpx.ConnectError("connection refused")
        return httpx.Response(200)

    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        calls = asyncio.run(run_pinger(flaky, until_calls=3))
    assert len(calls) >= 3  # it kept going after the failure
    assert "keep-awake ping" in caplog.text and "failed" in caplog.text


def test_an_error_response_is_logged_and_the_loop_carries_on(caplog):
    def broken_then_fine(n, _request):
        return httpx.Response(502 if n == 1 else 200)

    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        calls = asyncio.run(run_pinger(broken_then_fine, until_calls=3))
    assert len(calls) >= 3
    assert "502" in caplog.text


# --- the settings ---

def settings_with(tmp_path, **overrides):
    return Settings(session_secret="test-secret", database_url=f"sqlite:///{tmp_path / 't.db'}", _env_file=None, **overrides)


def test_it_is_off_by_default(tmp_path):
    assert settings_with(tmp_path, public_url="https://x.example.com").keep_awake_url is None


def test_it_needs_our_public_address_to_know_what_to_ping(tmp_path):
    assert settings_with(tmp_path, keep_awake_minutes=10).keep_awake_url is None


def test_the_health_url_is_built_from_the_public_address(tmp_path):
    on = settings_with(tmp_path, keep_awake_minutes=10, public_url="https://macro.example.com/")
    assert on.keep_awake_url == "https://macro.example.com/healthz"  # no double slash


def test_zero_or_negative_minutes_switch_it_off(tmp_path):
    for minutes in (0, -5):
        assert settings_with(tmp_path, keep_awake_minutes=minutes, public_url="https://x.example.com").keep_awake_url is None


# --- wiring into the app ---

def record_pinger_starts(monkeypatch):
    """Replace the loop with one that notes it started, and whether it was stopped when the app shut down."""
    events = {"started": [], "stopped": 0}

    async def fake_keep_awake(url, interval_seconds, client):
        events["started"].append((url, interval_seconds))
        try:
            await asyncio.Event().wait()  # run until cancelled, like the real one
        except asyncio.CancelledError:
            events["stopped"] += 1
            raise

    monkeypatch.setattr(keepalive, "keep_awake", fake_keep_awake)
    return events


def test_the_pinger_runs_while_the_app_is_up_and_stops_when_it_shuts_down(tmp_path, monkeypatch):
    events = record_pinger_starts(monkeypatch)
    app = create_app(settings_with(tmp_path, keep_awake_minutes=10, public_url="https://macro.example.com"), ask_llm=fake_llm)
    with TestClient(app) as client:
        assert client.get("/healthz").json() == {"status": "ok"}  # the app works normally with it running
        assert events["started"] == [("https://macro.example.com/healthz", 600)]
        assert events["stopped"] == 0
    assert events["stopped"] == 1  # cancelled cleanly on shutdown


def test_no_pinger_is_started_unless_it_is_switched_on(tmp_path, monkeypatch):
    events = record_pinger_starts(monkeypatch)
    with TestClient(create_app(settings_with(tmp_path), ask_llm=fake_llm)):
        pass
    assert events == {"started": [], "stopped": 0}


# --- the deployment config ---

def test_render_is_configured_to_ping_more_often_than_its_idle_limit():
    blueprint = yaml.safe_load((Path(__file__).parent.parent / "render.yaml").read_text())
    env = {item["key"]: item.get("value") for item in blueprint["services"][0]["envVars"]}
    assert 0 < float(env["KEEP_AWAKE_MINUTES"]) < RENDER_IDLE_LIMIT_MINUTES  # any slower and the service still sleeps
