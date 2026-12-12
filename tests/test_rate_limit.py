"""Brute-force protection on sign-in and signup."""
import pytest

from app import ratelimit
from app.ratelimit import RateLimiter

PASSWORD = "Password123!"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_limiter_blocks_after_the_limit_and_recovers_when_the_window_passes():
    clock = Clock()
    limiter = RateLimiter(limit=3, window=60, clock=clock)
    for _ in range(3):
        assert limiter.retry_after("k") == 0
        limiter.record("k")
    assert 0 < limiter.retry_after("k") <= 61
    assert limiter.retry_after("other") == 0
    clock.now += 61
    assert limiter.retry_after("k") == 0


def test_limiter_clear_forgets_a_key():
    limiter = RateLimiter(limit=1, window=60)
    limiter.record("k")
    assert limiter.retry_after("k") > 0
    limiter.clear("k")
    assert limiter.retry_after("k") == 0


def test_limiter_memory_is_bounded(monkeypatch):
    monkeypatch.setattr(ratelimit, "_MAX_KEYS", 50)
    limiter = RateLimiter(limit=1, window=3600)
    for i in range(500):
        limiter.record(f"k{i}")
    assert len(limiter._events) <= 50


def _login(client, email, password, ip="198.51.100.7"):
    return client.post("/auth/login", json={"email": email, "password": password},
                       headers={"X-Forwarded-For": ip})


def test_an_account_is_locked_after_repeated_wrong_passwords(client, auth_headers):
    for _ in range(10):
        assert _login(client, "admin@test.com", "wrong-password").status_code == 401
    blocked = _login(client, "admin@test.com", "wrong-password")
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    # Even the right password waits, otherwise guessing could continue until it hits.
    assert _login(client, "admin@test.com", PASSWORD).status_code == 429


def test_unknown_emails_are_limited_the_same_way(client):
    """No difference between an existing and a non-existing account (no enumeration)."""
    for _ in range(10):
        assert _login(client, "nobody@nowhere.test", "whatever-pass").status_code == 401
    assert _login(client, "nobody@nowhere.test", "whatever-pass").status_code == 429


def test_a_successful_login_clears_the_account_counter(client, auth_headers):
    for _ in range(5):
        _login(client, "admin@test.com", "wrong-password")
    assert _login(client, "admin@test.com", PASSWORD).status_code == 200
    for _ in range(9):
        assert _login(client, "admin@test.com", "wrong-password").status_code == 401


def test_one_address_cannot_try_many_accounts(client):
    for i in range(30):
        assert _login(client, f"user{i}@nowhere.test", "whatever-pass", ip="203.0.113.50").status_code == 401
    assert _login(client, "user99@nowhere.test", "whatever-pass", ip="203.0.113.50").status_code == 429
    # A different address is unaffected.
    assert _login(client, "user99@nowhere.test", "whatever-pass", ip="203.0.113.51").status_code == 401


def test_a_forged_forwarded_for_header_cannot_dodge_the_address_limit(client):
    """Only the last entry (added by the proxy) counts, not what the caller prepends."""
    for i in range(30):
        forged = f"10.0.0.{i}, 203.0.113.60"
        client.post("/auth/login", json={"email": f"x{i}@nowhere.test", "password": "whatever-pass"},
                    headers={"X-Forwarded-For": forged})
    resp = client.post("/auth/login", json={"email": "x99@nowhere.test", "password": "whatever-pass"},
                       headers={"X-Forwarded-For": "10.9.9.9, 203.0.113.60"})
    assert resp.status_code == 429


def test_signup_attempts_are_limited_per_address(client):
    body = {"email": "bot@example.com", "password": PASSWORD}
    for _ in range(5):
        assert client.post("/auth/register", json=body, headers={"X-Forwarded-For": "192.0.2.10"}).status_code != 429
    resp = client.post("/auth/register", json=body, headers={"X-Forwarded-For": "192.0.2.10"})
    assert resp.status_code == 429
    assert client.post("/auth/register", json=body, headers={"X-Forwarded-For": "192.0.2.11"}).status_code != 429
