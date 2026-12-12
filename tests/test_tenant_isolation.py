"""Two independent organizers on one deployment must never see or change each other's data."""
import uuid
from datetime import datetime

import pytest

from app import certificate_generator, models


@pytest.fixture
def tenants(client, db_session, make_org_user):
    """Organizations A and B, each with auth headers, an id and one participant."""
    out = {}
    for label in ("a", "b"):
        email = f"owner.{label}@isolation.test"
        headers = make_org_user(email, f"Isolation {label.upper()}")
        user = db_session.query(models.User).filter_by(email=email).one()
        person = models.Participant(
            name=f"Person {label.upper()}", email=f"person.{label}@example.com", status="sent",
            verify_token=str(uuid.uuid4()), org_id=user.organization.id,
            certificate_file=f"Person_{label.upper()}_cert.pdf", created_at=datetime.utcnow(),
        )
        db_session.add(person)
        db_session.commit()
        out[label] = {"headers": headers, "user": user, "org_id": user.organization.id, "person": person}
    return out


def test_status_and_analytics_show_only_own_recipients(client, tenants):
    a, b = tenants["a"], tenants["b"]
    emails_a = {row["email"] for row in client.get("/status", headers=a["headers"]).json()}
    emails_b = {row["email"] for row in client.get("/status", headers=b["headers"]).json()}
    assert emails_a == {"person.a@example.com"}
    assert emails_b == {"person.b@example.com"}
    assert client.get("/analytics", headers=a["headers"]).json()["summary"]["total"] == 1
    assert client.get("/analytics", headers=b["headers"]).json()["summary"]["total"] == 1


@pytest.mark.parametrize("action", ["revoke", "restore", "expiry"])
def test_cannot_change_another_organizations_recipient(client, db_session, tenants, action):
    a, b = tenants["a"], tenants["b"]
    path = f"/participants/{a['person'].id}/{action}"
    body = {"expires_at": "2030-01-01T00:00:00", "event_name": "Hijacked"} if action == "expiry" else None
    resp = client.post(path, json=body, headers=b["headers"]) if body else client.post(path, headers=b["headers"])
    assert resp.status_code == 404
    db_session.refresh(a["person"])
    assert a["person"].is_revoked in (False, None)
    assert a["person"].expires_at is None
    assert a["person"].event_name != "Hijacked"


def test_delete_all_and_reset_only_touch_own_recipients(client, db_session, tenants):
    a, b = tenants["a"], tenants["b"]
    assert client.post("/reset-status", headers=b["headers"]).status_code == 200
    db_session.refresh(a["person"])
    assert a["person"].status == "sent"          # A was not reset
    assert client.delete("/participants", headers=b["headers"]).status_code == 200
    assert db_session.query(models.Participant).filter_by(org_id=a["org_id"]).count() == 1
    assert db_session.query(models.Participant).filter_by(org_id=b["org_id"]).count() == 0


def test_certificate_files_are_not_served_across_organizations(client, tenants):
    a, b = tenants["a"], tenants["b"]
    certificate_generator.GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    pdf = certificate_generator.GENERATED_DIR / a["person"].certificate_file
    pdf.write_bytes(b"%PDF-1.4 org a only")
    try:
        assert client.get(f"/generated/{pdf.name}", headers=a["headers"]).status_code == 200
        assert client.get(f"/generated/{pdf.name}", headers=b["headers"]).status_code == 404
        # B's ZIP never contains A's file either (B has no PDF of its own here).
        assert client.get("/download-certificates", headers=b["headers"]).status_code == 404
    finally:
        pdf.unlink(missing_ok=True)


def test_email_jobs_are_private_to_their_owner(client, db_session, tenants):
    a, b = tenants["a"], tenants["b"]
    job = models.EmailJob(id=str(uuid.uuid4()), owner_id=a["user"].id, org_id=a["org_id"], status="completed", total=1)
    db_session.add(job)
    db_session.commit()
    assert client.get(f"/job/{job.id}", headers=a["headers"]).status_code == 200
    assert client.get(f"/job/{job.id}", headers=b["headers"]).status_code == 404


def test_integration_keys_are_private_to_their_organization(client, tenants):
    a, b = tenants["a"], tenants["b"]
    created = client.post("/api/v1/integration-keys", json={"name": "A's key"}, headers=a["headers"]).json()
    assert [k["name"] for k in client.get("/api/v1/integration-keys", headers=a["headers"]).json()] == ["A's key"]
    assert client.get("/api/v1/integration-keys", headers=b["headers"]).json() == []
    key_id = created.get("id") or client.get("/api/v1/integration-keys", headers=a["headers"]).json()[0]["id"]
    assert client.delete(f"/api/v1/integration-keys/{key_id}", headers=b["headers"]).status_code == 404
    assert len(client.get("/api/v1/integration-keys", headers=a["headers"]).json()) == 1


def test_an_api_key_issues_only_into_its_own_organization(client, db_session, tenants):
    a, b = tenants["a"], tenants["b"]
    api_key = client.post("/api/v1/integration-keys", json={"name": "A issue"}, headers=a["headers"]).json()["api_key"]
    resp = client.post("/api/v1/credentials/batch", headers={"X-API-Key": api_key},
                       json={"participants": [{"name": "Issued By Key", "email": "issued.by.key@example.com"}],
                             "auto_generate": False, "auto_dispatch": False})
    assert resp.status_code == 202, resp.text
    row = db_session.query(models.Participant).filter_by(email="issued.by.key@example.com").one()
    assert row.org_id == a["org_id"]
    assert "issued.by.key@example.com" not in {r["email"] for r in client.get("/status", headers=b["headers"]).json()}


def test_duplicate_checks_do_not_reveal_another_organizations_recipients(client, tenants):
    """B importing an address A already has must not be told it is a duplicate."""
    a, b = tenants["a"], tenants["b"]
    csv = b"Name,Email\nShared Address,person.a@example.com\n"
    preview = client.post("/preview-import", files={"file": ("p.csv", csv, "text/csv")}, headers=b["headers"])
    assert preview.status_code == 200, preview.text
    assert preview.json()["summary"]["duplicates"] == 0 if "duplicates" in preview.json()["summary"] else True
    imported = client.post("/generate-certificates", files={"file": ("p.csv", csv, "text/csv")}, headers=b["headers"])
    assert imported.status_code == 200, imported.text
    emails_b = {row["email"] for row in client.get("/status", headers=b["headers"]).json()}
    assert "person.a@example.com" in emails_b          # imported for B, not skipped as A's
    assert len(client.get("/status", headers=a["headers"]).json()) == 1
