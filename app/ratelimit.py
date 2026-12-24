import time
from collections import defaultdict, deque


class RateLimiter:
    """At most `limit` actions per `window_seconds` for each key (here: each person).

    Kept in memory, so it resets when the app restarts. That's fine for protecting a free quota.
    A limit of 0 or less means "no limit".
    """

    def __init__(self, limit: int, window_seconds: int = 3600, clock=time.monotonic) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def try_acquire(self, key: str) -> int:
        """Records one action and returns 0, or returns the seconds to wait if over the limit."""
        if self._limit <= 0:
            return 0
        now = self._clock()
        events = self._events[key]
        while events and now - events[0] >= self._window:
            events.popleft()
        if len(events) >= self._limit:
            return max(1, int(events[0] + self._window - now) + 1)
        events.append(now)
        return 0
