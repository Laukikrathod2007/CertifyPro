"""Erase one recipient's data (privacy request)."""
import uuid
from datetime import datetime

from app import main, models


def _org(db, make_org_user, label):
    headers = make_org_user(f"erase.{label}@tenant.test", f"Erase {label}")
    user = db.query(models.User).filter_by(email=f"erase.{label}@tenant.test").one()
    return headers, user


def _person(db, org_id, name, storage_key=None):
    p = models.Participant(name=name, email=f"{uuid.uuid4().hex[:6]}@example.com", status="sent", verify_token=str(uuid.uuid4()),
                           org_id=org_id, created_at=datetime.utcnow(), storage_key=storage_key)
    db.add(p)
    db.commit()
    db.add(models.SendAttempt(participant_id=p.id, status="sent", provider="brevo"))
    db.commit()
    return p


class FakeStorage:
    def __init__(self):
        self.deleted = []

    def delete_file(self, key):
        self.deleted.append(key)


def test_erase_removes_the_person_their_history_and_their_pdf(client, db_session, make_org_user, monkeypatch):
    headers, user = _org(db_session, make_org_user, "own")
    keep = _person(db_session, user.organization.id, "Keep Me")
    gone = _person(db_session, user.organization.id, "Erase Me", storage_key="certificates/org_1/x.pdf")
    gone_id, gone_token, keep_id = gone.id, gone.verify_token, keep.id
    storage = FakeStorage()
    monkeypatch.setattr(main, "get_certificate_storage", lambda: storage)

    r = client.delete(f"/participants/{gone_id}", headers=headers)
    assert r.status_code == 200
    assert storage.deleted == ["certificates/org_1/x.pdf"]
    assert db_session.query(models.Participant).filter_by(id=gone_id).first() is None
    assert db_session.query(models.SendAttempt).filter_by(participant_id=gone_id).count() == 0
    assert client.get(f"/verify/{gone_token}").status_code == 404
    # everyone else is untouched
    assert db_session.query(models.Participant).filter_by(id=keep_id).first() is not None
    assert db_session.query(models.SendAttempt).filter_by(participant_id=keep_id).count() == 1


def test_cannot_erase_another_organizations_recipient_or_without_sign_in(client, db_session, make_org_user):
    headers_a, _ = _org(db_session, make_org_user, "a")
    _, user_b = _org(db_session, make_org_user, "b")
    theirs = _person(db_session, user_b.organization.id, "Not Yours")
    assert client.delete(f"/participants/{theirs.id}", headers=headers_a).status_code == 404
    assert client.delete(f"/participants/{theirs.id}").status_code in (401, 403)
    assert db_session.query(models.Participant).filter_by(id=theirs.id).first() is not None


def test_erase_waits_for_a_running_send(client, db_session, make_org_user):
    headers, user = _org(db_session, make_org_user, "job")
    p = _person(db_session, user.organization.id, "Mid Send")
    db_session.add(models.EmailJob(id=str(uuid.uuid4()), owner_id=user.id, org_id=user.organization.id, status="running", total=1))
    db_session.commit()
    assert client.delete(f"/participants/{p.id}", headers=headers).status_code == 409
    assert db_session.query(models.Participant).filter_by(id=p.id).first() is not None
