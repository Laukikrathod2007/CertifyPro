"""Send one person's certificate again."""
import uuid
from datetime import datetime

from app import models


def _person(db, org_id, status="sent"):
    p = models.Participant(name="Fay Forgot", email=f"fay.{uuid.uuid4().hex[:6]}@example.com", status=status,
                           verify_token=str(uuid.uuid4()), org_id=org_id, created_at=datetime.utcnow(), error_message="old error")
    db.add(p)
    db.commit()
    return p


def _org(db, make_org_user, label):
    headers = make_org_user(f"resend.{label}@tenant.test", f"Resend {label}")
    return headers, db.query(models.User).filter_by(email=f"resend.{label}@tenant.test").one().organization.id


def test_resend_puts_a_sent_person_back_in_the_queue(client, db_session, make_org_user):
    headers, org_id = _org(db_session, make_org_user, "own")
    p = _person(db_session, org_id, "sent")
    r = client.post(f"/participants/{p.id}/resend", headers=headers)
    assert r.status_code == 200
    db_session.refresh(p)
    assert p.status == "pending" and p.error_message is None


def test_resend_cannot_touch_another_organizations_recipient(client, db_session, make_org_user):
    headers_a, _ = _org(db_session, make_org_user, "a")
    _, org_b = _org(db_session, make_org_user, "b")
    theirs = _person(db_session, org_b, "sent")
    assert client.post(f"/participants/{theirs.id}/resend", headers=headers_a).status_code == 404
    db_session.refresh(theirs)
    assert theirs.status == "sent"


def test_resend_needs_sign_in_and_waits_for_a_running_job(client, db_session, make_org_user):
    headers, org_id = _org(db_session, make_org_user, "job")
    p = _person(db_session, org_id, "failed")
    assert client.post(f"/participants/{p.id}/resend").status_code in (401, 403)
    user = db_session.query(models.User).filter_by(email="resend.job@tenant.test").one()
    db_session.add(models.EmailJob(id=str(uuid.uuid4()), owner_id=user.id, org_id=org_id, status="running", total=1))
    db_session.commit()
    assert client.post(f"/participants/{p.id}/resend", headers=headers).status_code == 409
    db_session.refresh(p)
    assert p.status == "failed"
