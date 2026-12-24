from app.ratelimit import RateLimiter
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
    assert limiter.try_acquire("priya") == 0
    clock.now = 100
    assert limiter.try_acquire("priya") == 0
    clock.now = 200
    wait = limiter.try_acquire("priya")
    assert 3300 <= wait <= 3500  # first use was at t=0, so about 3400s until it frees up


def test_the_window_slides():
    clock = FakeClock()
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    assert limiter.try_acquire("priya") == 0
    assert limiter.try_acquire("priya") > 0
    clock.now = 61
    assert limiter.try_acquire("priya") == 0


def test_people_have_separate_allowances():
    limiter = RateLimiter(limit=1, clock=FakeClock())
    assert limiter.try_acquire("priya") == 0
    assert limiter.try_acquire("rahul") == 0
    assert limiter.try_acquire("priya") > 0


def test_zero_means_unlimited():
    limiter = RateLimiter(limit=0, clock=FakeClock())
    assert all(limiter.try_acquire("priya") == 0 for _ in range(1000))


def test_blocked_attempts_do_not_extend_the_wait():
    clock = FakeClock()
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.try_acquire("priya")
    for second in range(1, 30):
        clock.now = second
        limiter.try_acquire("priya")  # hammering the button while blocked
    clock.now = 61
    assert limiter.try_acquire("priya") == 0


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
