"""Password reset by email: one-time link, same answer for unknown addresses, no token reuse."""
import re

import pytest

from app import auth, main, models


@pytest.fixture
def outbox(monkeypatch):
    sent = []

    def fake(to_email, to_name, subject, text_body, html_body, db):
        sent.append({"to": to_email, "subject": subject, "text": text_body})
        return "test"

    monkeypatch.setattr(main, "send_account_email", fake)
    monkeypatch.setenv("VERIFY_BASE_URL", "https://certifypro.example")
    return sent


def _user(db_session, email="forgot@example.com", password="Old-password-1"):
    user = models.User(email=email, full_name="Fay Forgot", hashed_password=auth.hash_password(password))
    db_session.add(user)
    db_session.commit()
    return user


def _token(outbox):
    match = re.search(r"reset-password\?token=([\w.\-]+)", outbox[-1]["text"])
    assert match, outbox[-1]["text"]
    return match.group(1)


def test_reset_link_sets_a_new_password_once(client, db_session, outbox):
    _user(db_session)
    r = client.post("/auth/forgot-password", json={"email": "  Forgot@Example.com "})
    assert r.status_code == 200
    assert len(outbox) == 1 and outbox[0]["to"] == "forgot@example.com"
    assert outbox[0]["text"].count("https://certifypro.example/reset-password?token=") == 1
    token = _token(outbox)

    assert client.post("/auth/reset-password", json={"token": token, "new_password": "Brand-new-pass-2"}).status_code == 200
    assert client.post("/auth/login", json={"email": "forgot@example.com", "password": "Old-password-1"}).status_code == 401
    assert client.post("/auth/login", json={"email": "forgot@example.com", "password": "Brand-new-pass-2"}).status_code == 200
    # The same link must not work a second time.
    again = client.post("/auth/reset-password", json={"token": token, "new_password": "Another-pass-3"})
    assert again.status_code == 400


def test_unknown_address_gets_the_same_answer_and_no_email(client, outbox):
    known = client.post("/auth/forgot-password", json={"email": "nobody@example.com"})
    assert known.status_code == 200
    assert outbox == []
    assert "on its way" in known.json()["message"]


def test_bad_tokens_and_weak_passwords_are_rejected(client, db_session, outbox):
    user = _user(db_session)
    assert client.post("/auth/reset-password", json={"token": "garbage", "new_password": "Long-enough-1"}).status_code == 400
    client.post("/auth/forgot-password", json={"email": user.email})
    token = _token(outbox)
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "short"}).status_code == 400
    # a rejected password does not burn the link
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "Long-enough-1"}).status_code == 200


def test_reset_token_is_not_an_access_token(client, db_session, outbox):
    user = _user(db_session)
    token = auth.create_reset_token(user)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_disabled_account_gets_no_link(client, db_session, outbox):
    user = _user(db_session)
    user.is_active = False
    db_session.commit()
    assert client.post("/auth/forgot-password", json={"email": user.email}).status_code == 200
    assert outbox == []


def test_requests_are_rate_limited_per_account(client, db_session, outbox):
    _user(db_session)
    for _ in range(3):
        assert client.post("/auth/forgot-password", json={"email": "forgot@example.com"}).status_code == 200
    blocked = client.post("/auth/forgot-password", json={"email": "forgot@example.com"})
    assert blocked.status_code == 429 and "Retry-After" in blocked.headers
    assert len(outbox) == 3
