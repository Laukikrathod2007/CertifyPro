import uuid
from datetime import datetime, timedelta
import pytest
from app import models


def test_preview_certificate(client, org_auth_headers):
    auth_headers = org_auth_headers
    resp = client.get("/preview?name=Test%20User", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert len(resp.content) > 1000


def test_verify_and_claim_certificate(client, db_session, org_auth_headers):
    auth_headers = org_auth_headers
    token = str(uuid.uuid4())
    participant = models.Participant(
        name="Laukik Rathod",
        display_name="Laukik Rathod",
        email="laukik@test.com",
        status="sent",
        verify_token=token,
        created_at=datetime.utcnow(),
    )
    db_session.add(participant)
    db_session.commit()

    # 1. Verify endpoint
    verify_resp = client.get(f"/verify/{token}")
    assert verify_resp.status_code == 200
    assert "Certificate Verified" in verify_resp.text
    assert "Laukik Rathod" in verify_resp.text

    # 2. Claim endpoint
    claim_resp = client.get(f"/claim/{token}")
    assert claim_resp.status_code == 200
    assert "Congratulations!" in claim_resp.text
    assert "Laukik Rathod" in claim_resp.text

    db_session.refresh(participant)
    assert participant.claimed_at is not None

    # 3. Test Revoked certificate
    participant.is_revoked = True
    db_session.commit()

    revoked_resp = client.get(f"/verify/{token}")
    assert revoked_resp.status_code == 200
    assert "Certificate Revoked" in revoked_resp.text

    # 4. Test Expired certificate
    participant.is_revoked = False
    participant.expires_at = datetime.utcnow() - timedelta(days=1)
    db_session.commit()

    expired_resp = client.get(f"/verify/{token}")
    assert expired_resp.status_code == 200
    assert "Certificate Expired" in expired_resp.text

    # 5. Non-existent token returns 404
    missing_resp = client.get(f"/verify/{uuid.uuid4()}")
    assert missing_resp.status_code == 404
    assert "Certificate Not Found" in missing_resp.text


def test_headless_json_verification_api(client, db_session):
    token = str(uuid.uuid4())
    participant = models.Participant(
        name="API Verified User",
        display_name="API Verified User",
        email="apiverified@test.com",
        status="sent",
        verify_token=token,
        event_name="AI Systems 2026",
        created_at=datetime.utcnow(),
    )
    db_session.add(participant)
    db_session.commit()

    # 1. Test dedicated JSON verification endpoint
    resp = client.get(f"/api/v1/verify/{token}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is True
    assert data["status"] == "verified"
    assert data["recipient"]["name"] == "API Verified User"
    assert data["credential"]["event_name"] == "AI Systems 2026"
    assert "linkedin_add_profile_url" in data["links"]
    assert "download_pdf_url" in data["links"]

    # 2. Test Content Negotiation on /verify/{token}
    header_resp = client.get(f"/verify/{token}", headers={"Accept": "application/json"})
    assert header_resp.status_code == 200
    assert header_resp.headers["content-type"] == "application/json"
    header_data = header_resp.json()
    assert header_data["valid"] is True
    assert header_data["status"] == "verified"

    # 3. Test non-existent token returns 404 JSON
    missing_resp = client.get(f"/api/v1/verify/{uuid.uuid4()}")
    assert missing_resp.status_code == 404


def test_generate_pending_uses_the_organization_design(client, org_auth_headers, db_session, monkeypatch):
    auth_headers = org_auth_headers
    """Generate-pending must render with the organization's layout and template,
    not the shared defaults."""
    import json
    from pathlib import Path

    from app import main, models

    if client.get("/organizations/me", headers=auth_headers).json()["organization"] is None:
        assert client.post("/organizations", json={"name": "Design Org"}, headers=auth_headers).status_code == 200
    user = db_session.query(models.User).filter(models.User.email == "admin@test.com").first()
    org = user.organization
    org.custom_layout = json.dumps({"color": "#123456"})
    db_session.add(models.Participant(
        name="Pending Person", email="pending@example.com", status="pending",
        verify_token="tok-generate-pending", org_id=org.id,
        attributes_json=json.dumps({"course": "Python"}),
    ))
    db_session.commit()

    org_template = Path("org-template-marker.png")
    monkeypatch.setattr(main, "get_effective_template_path", lambda o: org_template if o and o.id == org.id else None)
    calls = []

    def fake_generate(**kwargs):
        calls.append(kwargs)
        return "certificates/fake.pdf", None

    monkeypatch.setattr(main, "generate_certificate", fake_generate)
    resp = client.post("/generate-pending", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["summary"]["generated"] >= 1

    call = next(c for c in calls if c["verify_token"] == "tok-generate-pending")
    assert call["layout"]["color"] == "#123456"
    assert call["template_path"] == org_template
    assert call["attributes"] == {"course": "Python"}


def test_delete_all_participants_removes_stored_pdfs(client, org_auth_headers, db_session, monkeypatch):
    auth_headers = org_auth_headers
    """Deleting all participants also deletes their PDFs from durable storage."""
    import uuid

    from app import main, models

    class Store:
        def __init__(self):
            self.files = {"certificates/a.pdf": b"a", "certificates/keep.pdf": b"k"}

        def delete_file(self, key):
            if key not in self.files:
                raise FileNotFoundError(key)
            del self.files[key]

    store = Store()
    monkeypatch.setattr(main, "get_certificate_storage", lambda: store)
    user = db_session.query(models.User).filter(models.User.email == "admin@test.com").first()
    org_id = user.organization.id if user.organization else None
    db_session.add_all([
        models.Participant(name="Stored A", email="stored.a@test.com", status="sent",
                           verify_token=str(uuid.uuid4()), org_id=org_id, storage_key="certificates/a.pdf"),
        models.Participant(name="Stored Gone", email="stored.gone@test.com", status="sent",
                           verify_token=str(uuid.uuid4()), org_id=org_id, storage_key="certificates/missing.pdf"),
    ])
    db_session.commit()

    resp = client.delete("/participants", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    # Its own PDF is gone, an already-missing one is ignored, unrelated files stay.
    assert store.files == {"certificates/keep.pdf": b"k"}


def test_zip_download_includes_pdfs_kept_only_in_storage(client, org_auth_headers, db_session, monkeypatch):
    """On R2 certificates have a storage key and no local file; the ZIP must still contain them."""
    import io
    import uuid
    import zipfile

    from app import main, models

    class Store:
        files = {"certificates/org_1/A_a_tok.pdf": b"%PDF-A", "certificates/org_1/B_b_tok.pdf": b"%PDF-B"}

        def get_file(self, key):
            if key not in self.files:
                raise FileNotFoundError(key)
            return self.files[key]

    monkeypatch.setattr(main, "get_certificate_storage", lambda: Store())
    user = db_session.query(models.User).filter(models.User.email == "admin@test.com").first()
    org_id = user.organization.id
    for name, key in (("A", "certificates/org_1/A_a_tok.pdf"), ("B", "certificates/org_1/B_b_tok.pdf"),
                      ("Gone", "certificates/org_1/missing.pdf")):
        db_session.add(models.Participant(
            name=name, email=f"{name.lower()}@example.com", status="sent",
            verify_token=str(uuid.uuid4()), org_id=org_id, storage_key=key, certificate_file=None,
        ))
    db_session.commit()

    resp = client.get("/download-certificates", headers=org_auth_headers)
    assert resp.status_code == 200, resp.text
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        assert sorted(zf.namelist()) == ["A_a_tok.pdf", "B_b_tok.pdf"]
        assert zf.read("A_a_tok.pdf") == b"%PDF-A"


def test_certificates_are_stored_under_the_organization_prefix():
    """Two organizations issuing the same name and email must not share a file."""
    from app import certificate_generator as cg

    store = cg.get_certificate_storage()
    key_a, _ = cg.generate_certificate(name="Same Person", email="same@example.com", org_id=101)
    key_b, _ = cg.generate_certificate(name="Same Person", email="same@example.com", org_id=202)
    try:
        assert key_a.startswith("certificates/org_101/")
        assert key_b.startswith("certificates/org_202/")
        assert key_a != key_b
        assert store.file_exists(key_a) and store.file_exists(key_b)
    finally:
        for key in (key_a, key_b):
            try:
                store.delete_file(key)
            except FileNotFoundError:
                pass


def test_participants_are_issued_into_their_organization_folder(client, org_auth_headers, db_session):
    """Generating through the API files each PDF under the issuing organization."""
    from app import models

    csv = b"Name,Email\nFolder Person,folder.person@example.com\n"
    resp = client.post("/generate-certificates", files={"file": ("p.csv", csv, "text/csv")}, headers=org_auth_headers)
    assert resp.status_code == 200, resp.text
    client.post("/generate-pending", headers=org_auth_headers)
    person = db_session.query(models.Participant).filter_by(email="folder.person@example.com").one()
    assert person.storage_key.startswith(f"certificates/org_{person.org_id}/")


def test_regenerating_certificates_keeps_custom_fields(client, org_auth_headers, db_session, monkeypatch):
    """Saving a layout regenerates every PDF; each person's custom fields must survive."""
    import json
    import uuid

    from app import main, models

    user = db_session.query(models.User).filter(models.User.email == "admin@test.com").first()
    org_id = user.organization.id
    db_session.add(models.Participant(
        name="Custom Fields", email="custom.fields@example.com", status="sent",
        verify_token=str(uuid.uuid4()), org_id=org_id, attributes_json=json.dumps({"course": "Python"}),
    ))
    db_session.commit()
    calls = []
    monkeypatch.setattr(main, "generate_certificate", lambda **kw: (calls.append(kw) or ("certificates/x.pdf", "")))

    resp = client.post("/layout", json={"name_x": 0.4, "name_y": 0.5}, headers=org_auth_headers)
    assert resp.status_code == 200, resp.text
    call = next(c for c in calls if c["email"] == "custom.fields@example.com")
    assert call["attributes"] == {"course": "Python"}
