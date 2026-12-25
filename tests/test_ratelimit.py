import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.ratelimit import Denied, RateLimiter
from tests.conftest import sign_in
from tests.helpers import HTMX, fake_llm


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


# --- the limiter itself ---

def test_allows_up_to_the_limit_then_says_how_long_to_wait():
    clock = FakeClock()
    limiter = RateLimiter(limit=2, window_seconds=3600, clock=clock)
    assert limiter.try_acquire("priya") is None
    clock.now = 100
    assert limiter.try_acquire("priya") is None
    clock.now = 200
    denied = limiter.try_acquire("priya")
    assert not denied.everyone
    assert 3300 <= denied.seconds <= 3500  # first use was at t=0, so about 3400s until it frees up


def test_the_window_slides():
    clock = FakeClock()
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    assert limiter.try_acquire("priya") is None
    assert limiter.try_acquire("priya") is not None
    clock.now = 61
    assert limiter.try_acquire("priya") is None


def test_people_have_separate_allowances():
    limiter = RateLimiter(limit=1, clock=FakeClock())
    assert limiter.try_acquire("priya") is None
    assert limiter.try_acquire("rahul") is None
    assert limiter.try_acquire("priya") is not None


def test_zero_means_unlimited():
    limiter = RateLimiter(limit=0, clock=FakeClock())
    assert all(limiter.try_acquire("priya") is None for _ in range(1000))


def test_blocked_attempts_do_not_extend_the_wait():
    clock = FakeClock()
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.try_acquire("priya")
    for second in range(1, 30):
        clock.now = second
        limiter.try_acquire("priya")  # hammering the button while blocked
    clock.now = 61
    assert limiter.try_acquire("priya") is None


def test_everyone_together_shares_one_cap():
    clock = FakeClock()
    limiter = RateLimiter(limit=5, window_seconds=60, clock=clock, total_limit=2)
    assert limiter.try_acquire("priya") is None
    assert limiter.try_acquire("voice:rahul") is None
    denied = limiter.try_acquire("coach:anu")  # anu hasn't used anything, but the app has
    assert denied.everyone and denied.seconds > 0
    clock.now = 61
    assert limiter.try_acquire("coach:anu") is None


def test_a_personal_block_does_not_use_up_the_shared_cap():
    limiter = RateLimiter(limit=1, clock=FakeClock(), total_limit=2)
    limiter.try_acquire("priya")
    for _ in range(5):
        assert not limiter.try_acquire("priya").everyone
    assert limiter.try_acquire("rahul") is None


@pytest.mark.parametrize(("seconds", "text"), [(1, "about 1 minute"), (60, "about 1 minute"), (61, "about 2 minutes")])
def test_wait_text_rounds_up_to_whole_minutes(seconds, text):
    assert Denied(seconds).wait_text == text


class CrowdedClock:
    """A slow clock that remembers the most requests that were ever checking the limiter at the same moment."""

    def __init__(self):
        self._lock = threading.Lock()
        self._inside = 0
        self.most_inside = 0

    def __call__(self) -> float:
        with self._lock:
            self._inside += 1
            self.most_inside = max(self.most_inside, self._inside)
        time.sleep(0.001)
        with self._lock:
            self._inside -= 1
        return 0.0


def test_simultaneous_requests_are_checked_one_at_a_time():
    taps, clock = 16, CrowdedClock()
    start = threading.Barrier(taps)
    limiter = RateLimiter(limit=5, clock=clock, total_limit=8)

    def tap(key: str) -> Denied | None:
        start.wait()  # every request arrives at the same moment, like a burst of taps
        return limiter.try_acquire(key)

    with ThreadPoolExecutor(max_workers=taps) as pool:
        results = list(pool.map(tap, ["priya", "rahul"] * (taps // 2)))
    assert clock.most_inside == 1  # otherwise two requests could both see the last free slot
    assert sum(result is None for result in results) == 8  # 5 + 5 personal allowances, but only 8 in total


# --- through the app ---

def counting_llm(app):
    calls = []

    def llm(system_prompt, text):
        calls.append(text)
        return fake_llm(system_prompt, text)

    app.state.ask_llm = llm
    return calls


def test_over_the_limit_shows_a_friendly_message_and_skips_the_ai(app, logged_in):
    from app.ratelimit import RateLimiter as Limiter

    app.state.ai_limiter = Limiter(limit=2)
    calls = counting_llm(app)
    form = {"text": "2 eggs", "day": "2026-01-05"}

    assert logged_in.post("/parse", data=form, headers=HTMX).status_code == 200
    logged_in.post("/parse", data=form, headers=HTMX)
    blocked = logged_in.post("/parse", data=form, headers=HTMX)

    assert "food lookups for this hour" in blocked.text
    assert blocked.headers["hx-retarget"] == "#parse-error"  # shown next to the text box
    assert len(calls) == 2  # the third request never reached Gemini


def test_one_persons_limit_does_not_block_another(app, browser_for):
    from app.ratelimit import RateLimiter as Limiter

    app.state.ai_limiter = Limiter(limit=1)
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    form = {"text": "2 eggs", "day": "2026-01-05"}

    priya.post("/parse", data=form, headers=HTMX)
    assert "food lookups" in priya.post("/parse", data=form, headers=HTMX).text
    assert "food lookups" not in rahul.post("/parse", data=form, headers=HTMX).text


def test_empty_submissions_do_not_use_up_the_allowance(app, logged_in):
    from app.ratelimit import RateLimiter as Limiter

    app.state.ai_limiter = Limiter(limit=1)
    for _ in range(5):
        logged_in.post("/parse", data={"text": "   ", "day": "2026-01-05"}, headers=HTMX)
    response = logged_in.post("/parse", data={"text": "2 eggs", "day": "2026-01-05"}, headers=HTMX)
    assert "food lookups" not in response.text
    assert 'name="calories"' in response.text  # a real review sheet came back


def test_the_shared_cap_explains_itself_and_skips_the_ai(app, browser_for):
    app.state.ai_limiter = RateLimiter(limit=5, total_limit=1)
    calls = counting_llm(app)
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    form = {"text": "2 eggs", "day": "2026-01-05"}

    priya.post("/parse", data=form, headers=HTMX)
    blocked = rahul.post("/parse", data=form, headers=HTMX)

    assert "FitSensAI has reached its AI limit for this hour" in blocked.text
    assert "food lookups" not in blocked.text  # rahul didn't use up his own allowance, so don't blame him
    assert len(calls) == 1


def test_the_shared_cap_comes_from_settings(settings):
    app = create_app(settings.model_copy(update={"ai_lookups_per_hour_total": 1}), ask_llm=fake_llm)
    with sign_in(TestClient(app, follow_redirects=False)) as client:
        form = {"text": "2 eggs", "day": "2026-01-05"}
        client.post("/parse", data=form, headers=HTMX)
        assert "FitSensAI has reached its AI limit" in client.post("/parse", data=form, headers=HTMX).text
