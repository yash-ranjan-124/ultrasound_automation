"""A minimal in-process sliding-window rate limiter.

Suits a single-instance research deployment; a distributed deployment would
need a shared store, which is out of scope for this phase.
"""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable


class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0) -> None:
        self._limit = limit
        self._window = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, clock: Callable[[], float] = time.monotonic) -> bool:
        now = clock()
        with self._lock:
            stale_keys = [
                candidate
                for candidate, bucket in self._events.items()
                if candidate != key and (not bucket or now - bucket[-1] >= self._window)
            ]
            for stale in stale_keys:
                self._events.pop(stale, None)

            events = self._events[key]
            while events and now - events[0] >= self._window:
                events.popleft()
            if len(events) >= self._limit:
                return False
            events.append(now)
            return True
