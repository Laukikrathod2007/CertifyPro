"""One organization must not be able to use up the shared daily email allowance."""
import json
import uuid
from datetime import datetime, timedelta

import pytest

from app import main, models


@pytest.fixture
def two_orgs(client, db_session, make_org_user):
    out = {}
    for label in ("a", "b"):
        email = f"limit.{label}@tenant.test"
        headers = make_org_user(email, f"Limit {label.upper()}")
        user = db_session.query(models.User).filter_by(email=email).one()
        out[label] = {"headers": headers, "user": user, "org_id": user.organization.id}
    return out


def _person(db, org_id, name, status="pending"):
    person = models.Participant(
        name=name, email=f"{name.lower().replace(' ', '.')}@example.com", status=status,
        verify_token=str(uuid.uuid4()), org_id=org_id, created_at=datetime.utcnow(),
    )
    db.add(person)
    db.commit()
    return person


def _attempt(db, person, status="sent", when=None):
    db.add(models.SendAttempt(participant_id=person.id, status=status, attempted_at=when or datetime.utcnow()))
    db.commit()


def test_sent_today_counts_only_this_organizations_successful_sends_from_today(db_session, two_orgs):
    a, b = two_orgs["a"], two_orgs["b"]
    mine = _person(db_session, a["org_id"], "Mine One", "sent")
    theirs = _person(db_session, b["org_id"], "Theirs One", "sent")
    _attempt(db_session, mine, "sent")
    _attempt(db_session, mine, "sent_to_backup")
    _attempt(db_session, mine, "failed")                                           # not a delivery
    _attempt(db_session, mine, "sent", when=datetime.utcnow() - timedelta(days=1))  # yesterday
    _attempt(db_session, theirs, "sent")                                           # someone else's
    assert main._org_emails_sent_today(db_session, a["org_id"]) == 2
    assert main._org_emails_sent_today(db_session, b["org_id"]) == 1


def test_daily_limit_defaults_to_100_and_can_be_changed_or_disabled(monkeypatch):
    monkeypatch.delenv("ORG_DAILY_EMAIL_LIMIT", raising=False)
    assert main._org_daily_email_limit() == 100
    monkeypatch.setenv("ORG_DAILY_EMAIL_LIMIT", "40")
    assert main._org_daily_email_limit() == 40
    monkeypatch.setenv("ORG_DAILY_EMAIL_LIMIT", "0")
    assert main._org_daily_email_limit() == 0          # 0 = no per-organization limit
    monkeypatch.setenv("ORG_DAILY_EMAIL_LIMIT", "banana")
    assert main._org_daily_email_limit() == 100


def test_send_is_refused_when_the_organization_is_at_its_limit(client, db_session, two_orgs, monkeypatch):
    monkeypatch.setenv("ORG_DAILY_EMAIL_LIMIT", "2")
    a, b = two_orgs["a"], two_orgs["b"]
    for i in range(2):
        _attempt(db_session, _person(db_session, a["org_id"], f"Done {i}", "sent"))
    _person(db_session, a["org_id"], "Waiting")
    _person(db_session, b["org_id"], "Other Waiting")

    blocked = client.post("/send-emails", headers=a["headers"])
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    assert "2" in blocked.json()["detail"]
    assert db_session.query(models.EmailJob).filter_by(org_id=a["org_id"]).count() == 0
    # The other organization is unaffected.
    assert client.post("/send-emails", headers=b["headers"]).status_code == 200


def test_send_is_trimmed_to_what_is_left_today(client, db_session, two_orgs, monkeypatch):
    monkeypatch.setenv("ORG_DAILY_EMAIL_LIMIT", "3")
    a = two_orgs["a"]
    _attempt(db_session, _person(db_session, a["org_id"], "Sent Today", "sent"))
    for i in range(5):
        _person(db_session, a["org_id"], f"Pending {i}")
    resp = client.post("/send-emails", headers=a["headers"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 2 and body["remaining_today"] == 2 and body["daily_limit"] == 3


def test_the_worker_stops_at_the_limit_and_leaves_the_rest_pending(db_session, two_orgs, monkeypatch):
    monkeypatch.setenv("ORG_DAILY_EMAIL_LIMIT", "2")
    a = two_orgs["a"]
    people = [_person(db_session, a["org_id"], f"Queue {i}") for i in range(4)]
    job_id = str(uuid.uuid4())
    db_session.add(models.EmailJob(id=job_id, owner_id=a["user"].id, org_id=a["org_id"], status="queued", total=4,
                                   target_participant_ids=json.dumps([p.id for p in people])))
    db_session.commit()
    monkeypatch.setattr(main, "generate_certificate", lambda **kw: ("certificates/x.pdf", ""))
    monkeypatch.setattr(main, "_email_pdf_args", lambda *a, **k: {"pdf_path": "", "pdf_bytes": b"%PDF", "pdf_filename": "x.pdf"})
    monkeypatch.setattr(main, "send_certificate_email", lambda **kw: "brevo")
    monkeypatch.setattr(main, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(main.time, "sleep", lambda s: None)

    main._run_email_job(job_id, subject="Hi", message_body="Body", org_id=a["org_id"])

    statuses = sorted(db_session.query(models.Participant).filter_by(org_id=a["org_id"]).all(), key=lambda p: p.id)
    assert [p.status for p in statuses].count("sent") == 2
    assert [p.status for p in statuses].count("pending") == 2
    job = db_session.query(models.EmailJob).filter_by(id=job_id).one()
    assert "daily" in (job.last_error or "").lower()


def test_a_limit_of_zero_means_unlimited(client, db_session, two_orgs, monkeypatch):
    monkeypatch.setenv("ORG_DAILY_EMAIL_LIMIT", "0")
    a = two_orgs["a"]
    for i in range(3):
        _attempt(db_session, _person(db_session, a["org_id"], f"Many {i}", "sent"))
    _person(db_session, a["org_id"], "Still Waiting")
    assert client.post("/send-emails", headers=a["headers"]).status_code == 200


def test_retry_failed_respects_the_daily_limit(client, db_session, two_orgs, monkeypatch):
    """The synchronous retry path sends email too, so it must stop at the limit."""
    monkeypatch.setenv("ORG_DAILY_EMAIL_LIMIT", "2")
    a = two_orgs["a"]
    _attempt(db_session, _person(db_session, a["org_id"], "Delivered 1", "sent"))
    failed = [_person(db_session, a["org_id"], f"Failed {i}", "failed") for i in range(3)]
    monkeypatch.setattr(main, "generate_certificate", lambda **kw: ("certificates/x.pdf", ""))
    monkeypatch.setattr(main, "_email_pdf_args", lambda *a, **k: {"pdf_path": "", "pdf_bytes": b"%PDF", "pdf_filename": "x.pdf"})
    monkeypatch.setattr(main, "send_certificate_email", lambda **kw: "brevo")
    monkeypatch.setattr(main.time, "sleep", lambda s: None)

    resp = client.post("/retry-failed", headers=a["headers"])
    assert resp.status_code == 200, resp.text
    for person in failed:
        db_session.refresh(person)
    statuses = [p.status for p in failed]
    assert statuses.count("sent") == 1            # 1 already delivered today + 1 = the limit of 2
    assert statuses.count("failed") == 2          # the rest wait for tomorrow
    # At the limit, a further retry is refused outright.
    again = client.post("/retry-failed", headers=a["headers"])
    assert again.status_code == 429 and int(again.headers["Retry-After"]) > 0
