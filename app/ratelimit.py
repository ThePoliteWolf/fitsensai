import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Denied:
    """An AI request that has to wait: for how long, and whether the whole app (not just this person) is at its cap."""

    seconds: int
    everyone: bool = False

    @property
    def wait_text(self) -> str:
        minutes = -(-self.seconds // 60)  # rounded up, so it never says "about 0 minutes"
        return f"about {minutes} minute{'s' if minutes != 1 else ''}"

    def explain(self, own_limit_message: str) -> str:
        """`own_limit_message` when this person used up their allowance, else the shared app-wide message."""
        if self.everyone:
            return f"FitSensAI has reached its AI limit for this hour. Try again in {self.wait_text}."
        return own_limit_message


class RateLimiter:
    """At most `limit` actions per `window_seconds` for each key (here: each person and AI feature), and at most
    `total_limit` for all keys together, so a few busy accounts can't spend all the Sarvam credits.

    Kept in memory, so it resets when the app restarts. That's fine for protecting a free quota.
    A limit of 0 or less means "no limit". Safe to share between threads: FastAPI runs plain `def` routes in a
    thread pool, so two requests can check the same allowance at the same moment.
    """

    def __init__(self, limit: int, window_seconds: int = 3600, clock=time.monotonic, total_limit: int = 0) -> None:
        self._limit = limit
        self._total_limit = total_limit
        self._window = window_seconds
        self._clock = clock
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._everyone: deque[float] = deque()
        self._lock = threading.Lock()

    def try_acquire(self, key: str) -> Denied | None:
        """Records one action and returns None, or says how long to wait. Blocked attempts aren't recorded."""
        with self._lock:
            now = self._clock()
            if wait := self._wait(self._everyone, self._total_limit, now):
                return Denied(wait, everyone=True)
            if wait := self._wait(self._events[key], self._limit, now):
                return Denied(wait)
            for events, limit in ((self._events[key], self._limit), (self._everyone, self._total_limit)):
                if limit > 0:
                    events.append(now)
            return None

    def _wait(self, events: deque[float], limit: int, now: float) -> int:
        """Seconds until `events` has room for one more (0 = room now). Forgets events older than the window."""
        if limit <= 0:
            return 0
        while events and now - events[0] >= self._window:
            events.popleft()
        if len(events) < limit:
            return 0
        return max(1, int(events[0] + self._window - now) + 1)
