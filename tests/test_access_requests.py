"""Access requests: landing form -> owner review -> personal single-use invite -> account."""
import re
from datetime import datetime, timedelta

import pytest

from app import access_requests, models


class _FakeSession:
    def close(self):
        pass


@pytest.fixture
def outbox(monkeypatch):
    sent = []

    def fake(to_email, to_name, subject, text_body, html_body, db):
        sent.append({"to": to_email, "subject": subject, "text": text_body, "html": html_body})
        return "test"

    monkeypatch.setattr(access_requests, "send_account_email", fake)
    monkeypatch.setattr(access_requests, "SessionLocal", lambda: _FakeSession())
    monkeypatch.setenv("VERIFY_BASE_URL", "https://certifypro.example")
    monkeypatch.delenv("ADMIN_EMAILS", raising=False)
    monkeypatch.delenv("ACCESS_NOTIFY_EMAIL", raising=False)
    return sent


@pytest.fixture
def owner(make_org_user, db_session):
    """The first account on a deployment is its owner."""
    db_session.query(models.AccessRequest).delete()
    headers = make_org_user("owner@platform.test", "Platform Owner")
    return headers


REQUEST = {
    "name": "Ananya Rao", "email": "Ananya@School.Example", "organization": "Orbit Society",
    "role": "Convener", "use_case": "events", "volume": "500_5000", "message": "Hackathon in March.",
}


def _submit(client, **over):
    body = dict(REQUEST)
    body.update(over)
    return client.post("/api/access-requests", json=body)


def _invite_link(outbox):
    mail = next(m for m in outbox if m["subject"].startswith("Your CertifyPro account"))
    match = re.search(r"/signup\?invite=(cpi_[\w\-]+)", mail["text"])
    assert match, mail["text"]
    return match.group(1)


def test_a_request_is_saved_and_both_people_are_emailed(client, db_session, owner, outbox):
    r = _submit(client)
    assert r.status_code == 202 and r.json()["ok"] is True
    row = db_session.query(models.AccessRequest).one()
    assert row.email == "ananya@school.example" and row.status == "pending" and row.organization == "Orbit Society"
    assert {m["to"] for m in outbox} == {"ananya@school.example", "owner@platform.test"}
    assert "Orbit Society" in next(m for m in outbox if m["to"] == "owner@platform.test")["text"]


def test_the_owner_email_uses_readable_labels(client, owner, outbox):
    _submit(client)
    text = next(m for m in outbox if m["to"] == "owner@platform.test")["text"]
    assert "Events and courses" in text and "500 to 5,000" in text
    assert "500_5000" not in text and "events\n" not in text


def test_bad_input_is_rejected_with_a_clear_message(client, db_session, owner, outbox):
    assert _submit(client, email="not-an-email").status_code == 422
    assert _submit(client, name="A").status_code == 422
    assert _submit(client, organization="").status_code == 422
    assert _submit(client, volume="a lot").status_code == 422
    assert db_session.query(models.AccessRequest).count() == 0 and outbox == []


def test_html_in_fields_is_escaped_in_the_owner_email(client, owner, outbox):
    _submit(client, organization="<script>alert(1)</script>", message="<img src=x onerror=alert(1)>")
    html = next(m for m in outbox if m["to"] == "owner@platform.test")["html"]
    assert "<script>" not in html and "<img src=x" not in html and "&lt;script&gt;" in html


def test_the_hidden_field_traps_bots(client, db_session, owner, outbox):
    r = _submit(client, website="http://spam.example")
    assert r.status_code == 202
    assert db_session.query(models.AccessRequest).count() == 0 and outbox == []


def test_repeat_and_known_addresses_get_the_same_answer_and_no_second_row(client, db_session, owner, outbox):
    first = _submit(client).json()
    again = _submit(client).json()
    assert first == again and db_session.query(models.AccessRequest).count() == 1
    known = _submit(client, email="owner@platform.test").json()    # already has an account
    assert known == first and db_session.query(models.AccessRequest).count() == 1


def test_the_form_is_rate_limited_per_address_and_per_email(client, owner, outbox):
    for i in range(2):
        assert _submit(client, email=f"same{i}@x.example").status_code == 202
    for _ in range(2):
        _submit(client, email="same@x.example")
    assert _submit(client, email="same@x.example").status_code == 429
    for i in range(10):
        r = _submit(client, email=f"other{i}@x.example")
        if r.status_code == 429:
            assert "Retry-After" in r.headers
            return
    pytest.fail("the per-address limit never applied")


def test_only_the_owner_can_review(client, make_org_user, owner, outbox):
    other = make_org_user("customer@tenant.test", "Customer Org")
    assert client.get("/api/admin/access-requests").status_code in (401, 403)
    assert client.get("/api/admin/access-requests", headers=other).status_code == 403
    assert client.get("/api/admin/access-requests", headers=owner).status_code == 200
    _submit(client)
    row_id = client.get("/api/admin/access-requests", headers=owner).json()["requests"][0]["id"]
    assert client.post(f"/api/admin/access-requests/{row_id}/approve", headers=other).status_code == 403
    assert client.post(f"/api/admin/access-requests/{row_id}/decline", headers=other).status_code == 403


def test_owner_can_list_filter_and_count(client, owner, outbox):
    _submit(client)
    _submit(client, email="second@x.example", name="Second Person")
    listing = client.get("/api/admin/access-requests", headers=owner).json()
    assert listing["counts"]["pending"] == 2 and len(listing["requests"]) == 2
    assert client.get("/api/admin/access-requests?status=approved", headers=owner).json()["requests"] == []
    assert client.get("/api/admin/access-requests?status=nonsense", headers=owner).status_code == 400
    me = client.get("/auth/me", headers=owner).json()
    assert me["is_admin"] is True and me["pending_access_requests"] == 2


def test_approval_emails_a_personal_link_that_creates_the_account_once(client, db_session, owner, outbox):
    _submit(client)
    row = db_session.query(models.AccessRequest).one()
    r = client.post(f"/api/admin/access-requests/{row.id}/approve", headers=owner)
    assert r.status_code == 200
    token = _invite_link(outbox)
    assert r.json()["invite_url"].endswith(token) and r.json()["request"]["invite_state"] == "active"
    # only a hash is stored
    db_session.refresh(row)
    assert row.invite_hash and token not in (row.invite_hash, row.name, row.email, row.organization)

    info = client.get(f"/api/invites/{token}")
    assert info.status_code == 200 and info.json()["email"] == "ananya@school.example" and info.json()["organization"] == "Orbit Society"

    # wrong email address for this invite
    wrong = client.post("/auth/register", json={"email": "someone.else@x.example", "password": "Long-enough-1", "invite_code": token})
    assert wrong.status_code == 403
    ok = client.post("/auth/register", json={"email": "Ananya@School.Example", "password": "Long-enough-1", "full_name": "Ananya Rao", "invite_code": token})
    assert ok.status_code == 200 and ok.json()["user"]["email"] == "ananya@school.example"
    db_session.refresh(row)
    assert row.status == "registered" and row.registered_at is not None and row.invite_hash is None
    # single use
    assert client.get(f"/api/invites/{token}").status_code == 404
    again = client.post("/auth/register", json={"email": "ananya@school.example", "password": "Long-enough-1", "invite_code": token})
    assert again.status_code == 403


def test_an_expired_invite_is_refused(client, db_session, owner, outbox):
    _submit(client)
    row = db_session.query(models.AccessRequest).one()
    client.post(f"/api/admin/access-requests/{row.id}/approve", headers=owner)
    token = _invite_link(outbox)
    row.invite_expires_at = datetime.utcnow() - timedelta(minutes=1)
    db_session.commit()
    assert client.get(f"/api/invites/{token}").status_code == 404
    r = client.post("/auth/register", json={"email": "ananya@school.example", "password": "Long-enough-1", "invite_code": token})
    assert r.status_code == 403
    listing = client.get("/api/admin/access-requests", headers=owner).json()["requests"][0]
    assert listing["invite_state"] == "expired"


def test_guessed_or_malformed_invites_never_work(client, owner, outbox):
    for bad in ("cpi_" + "a" * 32, "nope", "cpi_", "x" * 300):
        assert client.get(f"/api/invites/{bad}").status_code == 404
    r = client.post("/auth/register", json={"email": "x@y.example", "password": "Long-enough-1", "invite_code": "cpi_" + "b" * 32})
    assert r.status_code == 403


def test_reapproving_issues_a_fresh_link_and_the_old_one_stops_working(client, db_session, owner, outbox):
    _submit(client)
    row = db_session.query(models.AccessRequest).one()
    client.post(f"/api/admin/access-requests/{row.id}/approve", headers=owner)
    first = _invite_link(outbox)
    outbox.clear()
    client.post(f"/api/admin/access-requests/{row.id}/approve", headers=owner)
    second = _invite_link(outbox)
    assert first != second
    assert client.get(f"/api/invites/{first}").status_code == 404
    assert client.get(f"/api/invites/{second}").status_code == 200


def test_decline_blocks_the_invite_and_can_skip_the_email(client, db_session, owner, outbox):
    _submit(client)
    row = db_session.query(models.AccessRequest).one()
    client.post(f"/api/admin/access-requests/{row.id}/approve", headers=owner)
    token = _invite_link(outbox)
    outbox.clear()
    r = client.post(f"/api/admin/access-requests/{row.id}/decline", json={"send_email": False}, headers=owner)
    assert r.status_code == 200 and r.json()["request"]["status"] == "declined"
    assert outbox == []
    assert client.get(f"/api/invites/{token}").status_code == 404
    # declined people may be approved later
    assert client.post(f"/api/admin/access-requests/{row.id}/approve", headers=owner).status_code == 200


def test_decline_sends_a_polite_email_by_default(client, db_session, owner, outbox):
    _submit(client)
    row = db_session.query(models.AccessRequest).one()
    outbox.clear()
    client.post(f"/api/admin/access-requests/{row.id}/decline", headers=owner)
    assert [m["to"] for m in outbox] == ["ananya@school.example"] and "not able" in outbox[0]["text"]


def test_cannot_approve_someone_who_already_has_an_account_or_registered(client, db_session, owner, outbox):
    _submit(client)
    row = db_session.query(models.AccessRequest).one()
    db_session.add(models.User(email=row.email, hashed_password="x", is_active=True))
    db_session.commit()
    assert client.post(f"/api/admin/access-requests/{row.id}/approve", headers=owner).status_code == 409
    row.status = "registered"
    db_session.commit()
    assert client.post(f"/api/admin/access-requests/{row.id}/decline", headers=owner).status_code == 409


def test_admin_emails_setting_and_notify_address(client, db_session, make_org_user, outbox, monkeypatch):
    make_org_user("first@platform.test", "First Org")
    second = make_org_user("second@platform.test", "Second Org")
    monkeypatch.setenv("ADMIN_EMAILS", "second@platform.test")
    assert client.get("/api/admin/access-requests", headers=second).status_code == 200
    monkeypatch.setenv("ACCESS_NOTIFY_EMAIL", "inbox@platform.test")
    _submit(client)
    assert "inbox@platform.test" in {m["to"] for m in outbox}
