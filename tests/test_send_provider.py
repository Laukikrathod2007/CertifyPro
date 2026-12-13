"""Every successful send records which email provider delivered it."""
import json
import uuid
from datetime import datetime

from app import main, models


def _org_with_people(db_session, make_org_user, label, count, status):
    email = f"provider.{label}@tenant.test"
    headers = make_org_user(email, f"Provider {label}")
    user = db_session.query(models.User).filter_by(email=email).one()
    people = []
    for i in range(count):
        p = models.Participant(
            name=f"Person {label}{i}", email=f"person.{label}{i}@example.com", status=status,
            verify_token=str(uuid.uuid4()), org_id=user.organization.id, created_at=datetime.utcnow(),
        )
        db_session.add(p)
        people.append(p)
    db_session.commit()
    return headers, user, people


def _stub_sending(monkeypatch, provider):
    monkeypatch.setattr(main, "generate_certificate", lambda **kw: ("certificates/x.pdf", ""))
    monkeypatch.setattr(main, "_email_pdf_args", lambda *a, **k: {"pdf_path": "", "pdf_bytes": b"%PDF", "pdf_filename": "x.pdf"})
    monkeypatch.setattr(main, "send_certificate_email", lambda **kw: provider)
    monkeypatch.setattr(main.time, "sleep", lambda s: None)


def test_retry_path_records_the_provider(client, db_session, make_org_user, monkeypatch):
    headers, _user, people = _org_with_people(db_session, make_org_user, "retry", 2, "failed")
    _stub_sending(monkeypatch, "resend")
    assert client.post("/retry-failed", headers=headers).status_code == 200
    rows = db_session.query(models.SendAttempt).filter(
        models.SendAttempt.participant_id.in_([p.id for p in people]), models.SendAttempt.status == "sent"
    ).all()
    assert len(rows) == 2 and {r.provider for r in rows} == {"resend"}


def test_queue_worker_records_the_provider(db_session, make_org_user, monkeypatch):
    _headers, user, people = _org_with_people(db_session, make_org_user, "queue", 2, "pending")
    ids = [p.id for p in people]
    org_id = user.organization.id
    job_id = str(uuid.uuid4())
    db_session.add(models.EmailJob(id=job_id, owner_id=user.id, org_id=org_id, status="queued", total=2,
                                   target_participant_ids=json.dumps(ids)))
    db_session.commit()
    _stub_sending(monkeypatch, "brevo")
    monkeypatch.setattr(main, "SessionLocal", lambda: db_session)
    main._run_email_job(job_id, subject="Hi", message_body="Body", org_id=org_id)
    rows = db_session.query(models.SendAttempt).filter(
        models.SendAttempt.participant_id.in_(ids), models.SendAttempt.status == "sent"
    ).all()
    assert len(rows) == 2 and {r.provider for r in rows} == {"brevo"}
