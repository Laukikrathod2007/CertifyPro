"""Small in-memory sliding-window rate limiter for login and signup.

State lives in this process only, which matches the single-worker deployment
(`--workers 1`); a restart clears it. That is acceptable for slowing down
password guessing and bot signups, which is all it is used for.
"""

import threading
import time
from collections import deque
from typing import Callable, Deque, Dict

from fastapi import HTTPException, Request

_MAX_KEYS = 10_000


class RateLimiter:
    """Allow `limit` recorded events per `window` seconds for each key."""

    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window
        self._clock = clock
        self._events: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def _trim(self, key: str, now: float) -> Deque[float]:
        events = self._events.get(key)
        if events is None:
            return deque()
        while events and now - events[0] >= self.window:
            events.popleft()
        if not events:
            self._events.pop(key, None)
        return events

    def retry_after(self, key: str) -> int:
        """Seconds until `key` may try again; 0 if it is under the limit."""
        with self._lock:
            now = self._clock()
            events = self._trim(key, now)
            if len(events) < self.limit:
                return 0
            return max(1, int(events[0] + self.window - now) + 1)

    def record(self, key: str) -> None:
        with self._lock:
            now = self._clock()
            if len(self._events) >= _MAX_KEYS and key not in self._events:
                # Bound memory: forget the keys whose newest event is oldest.
                for stale in sorted(self._events, key=lambda k: self._events[k][-1])[: _MAX_KEYS // 10]:
                    self._events.pop(stale, None)
            events = self._events.setdefault(key, deque())
            events.append(now)
            self._trim(key, now)

    def clear(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


# Failed sign-ins: per account and per address, so neither one account being
# hammered from many addresses nor one address trying many accounts gets through.
LOGIN_BY_ACCOUNT = RateLimiter(limit=10, window=15 * 60)
LOGIN_BY_IP = RateLimiter(limit=30, window=15 * 60)
# Every signup attempt, successful or not.
REGISTER_BY_IP = RateLimiter(limit=5, window=60 * 60)

# Password-reset requests: every request counts, known account or not, so the limit
# cannot be used to find out which emails have accounts.
FORGOT_BY_ACCOUNT = RateLimiter(limit=3, window=60 * 60)
FORGOT_BY_IP = RateLimiter(limit=10, window=60 * 60)

# Access requests from the public landing form, and looking up invite links.
ACCESS_BY_IP = RateLimiter(limit=5, window=60 * 60)
ACCESS_BY_EMAIL = RateLimiter(limit=2, window=24 * 60 * 60)
INVITE_LOOKUP_BY_IP = RateLimiter(limit=30, window=15 * 60)

ALL_LIMITERS = (
    LOGIN_BY_ACCOUNT, LOGIN_BY_IP, REGISTER_BY_IP, FORGOT_BY_ACCOUNT, FORGOT_BY_IP,
    ACCESS_BY_IP, ACCESS_BY_EMAIL, INVITE_LOOKUP_BY_IP,
)


def reset_all() -> None:
    for limiter in ALL_LIMITERS:
        limiter.reset()


def client_ip(request: Request) -> str:
    """The caller's address.

    Behind Render's proxy the real address is the LAST X-Forwarded-For entry (the
    one the proxy appended); earlier entries are supplied by the caller and can be
    spoofed to dodge the limit.
    """
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        last = forwarded.split(",")[-1].strip()
        if last:
            return last
    return request.client.host if request.client else "unknown"


def enforce(*checks: "tuple[RateLimiter, str]") -> None:
    """Raise 429 with Retry-After if any (limiter, key) is over its limit."""
    wait = max((limiter.retry_after(key) for limiter, key in checks), default=0)
    if wait:
        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Please wait a few minutes and try again.",
            headers={"Retry-After": str(wait)},
        )
