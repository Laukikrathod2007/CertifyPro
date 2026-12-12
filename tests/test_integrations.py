import pytest
import uuid


def test_integration_keys_and_event_issuing(client, org_auth_headers):
    auth_headers = org_auth_headers
    # 1. Create an integration key
    create_resp = client.post("/api/v1/integration-keys", json={
        "name": "Google Forms Zapier Key"
    }, headers=auth_headers)
    assert create_resp.status_code == 200
    key_data = create_resp.json()
    assert "api_key" in key_data
    assert "id" in key_data
    api_key = key_data["api_key"]
    key_id = key_data["id"]

    # 2. List integration keys
    list_resp = client.get("/api/v1/integration-keys", headers=auth_headers)
    assert list_resp.status_code == 200
    keys = list_resp.json()
    assert any(k["id"] == key_id for k in keys)

    # 3. Post credential via external API
    idempotency_key = f"evt_{uuid.uuid4().hex[:12]}"
    cred_resp = client.post("/api/v1/credentials", json={
        "name": "Integration User",
        "email": "integration@test.com",
        "display_name": "Integration User Certificate",
        "event_name": "Hackathon 2026"
    }, headers={
        "X-API-Key": api_key,
        "Idempotency-Key": idempotency_key
    })
    assert cred_resp.status_code in (200, 202)
    cred_data = cred_resp.json()
    assert "participant_id" in cred_data
    assert "job_id" in cred_data
    assert cred_data["duplicate"] is False
    job_id = cred_data["job_id"]

    # 4. Check job status with the same API key
    job_resp = client.get(f"/api/v1/jobs/{job_id}", headers={"X-API-Key": api_key})
    assert job_resp.status_code == 200
    job_info = job_resp.json()
    assert job_info["job_id"] == job_id

    # 5. Same request with same idempotency key is detected as replay/duplicate
    replay_resp = client.post("/api/v1/credentials", json={
        "name": "Integration User",
        "email": "integration@test.com",
    }, headers={
        "X-API-Key": api_key,
        "Idempotency-Key": idempotency_key
    })
    assert replay_resp.status_code in (200, 202)
    replay_data = replay_resp.json()
    assert replay_data["duplicate"] is True

    # 6. Revoke the key
    del_resp = client.delete(f"/api/v1/integration-keys/{key_id}", headers=auth_headers)
    assert del_resp.status_code == 200

    # 7. Revoked key is rejected
    revoked_cred = client.post("/api/v1/credentials", json={
        "name": "Other User",
        "email": "other@test.com",
    }, headers={
        "X-API-Key": api_key,
        "Idempotency-Key": "new_evt_123"
    })
    assert revoked_cred.status_code == 401


def test_integration_unauthorized_and_invalid_keys(client):
    # Missing API key
    no_key_resp = client.post("/api/v1/credentials", json={"name": "No Key", "email": "nokey@test.com"})
    assert no_key_resp.status_code == 401

    # Invalid API key
    bad_key_resp = client.post("/api/v1/credentials", json={
        "name": "Bad Key", "email": "badkey@test.com"
    }, headers={"X-API-Key": "completely-invalid-key"})
    assert bad_key_resp.status_code == 401


def test_delete_nonexistent_integration_key(client, org_auth_headers):
    auth_headers = org_auth_headers
    del_resp = client.delete("/api/v1/integration-keys/999999", headers=auth_headers)
    assert del_resp.status_code == 404


def test_google_forms_script_asset(client, org_auth_headers):
    auth_headers = org_auth_headers
    resp = client.get("/integration-assets/google-forms.gs", headers=auth_headers)
    assert resp.status_code == 200
    assert "function" in resp.text


def test_batch_credentials_issuing(client, org_auth_headers):
    auth_headers = org_auth_headers
    # 1. Create an API key
    key_resp = client.post("/api/v1/integration-keys", json={"name": "Batch Automation Key"}, headers=auth_headers)
    assert key_resp.status_code == 200
    api_key = key_resp.json()["api_key"]

    # 2. Post batch of participants
    batch_payload = {
        "participants": [
            {"name": "Batch User One", "email": "batch1@test.com", "event_name": "DevCon 2026"},
            {"name": "Batch User Two", "email": "batch2@test.com", "event_name": "DevCon 2026"},
            {"name": "Batch User Duplicate", "email": "batch1@test.com", "event_name": "DevCon 2026"},
        ],
        "auto_generate": True,
        "auto_dispatch": False,
    }
    batch_resp = client.post("/api/v1/credentials/batch", json=batch_payload, headers={"X-API-Key": api_key})
    assert batch_resp.status_code in (200, 202)
    data = batch_resp.json()
    assert data["accepted"] is True
    assert data["summary"]["total_submitted"] == 3
    assert data["summary"]["ingested"] == 2
    assert data["summary"]["duplicates_skipped"] == 1
    assert data["summary"]["generated"] == 2


def test_google_sheets_preview_and_sync(client, org_auth_headers, monkeypatch):
    auth_headers = org_auth_headers
    mock_csv_content = b"Name,Email,Event\nSheet User 1,sheet1@test.com,Web3 Summit\nSheet User 2,sheet2@test.com,Web3 Summit\n"

    from app import main
    monkeypatch.setattr(main, "_fetch_sheet_csv_bytes", lambda url: mock_csv_content)

    test_url = "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms/edit#gid=0"

    # 1. Test Preview (dry-run)
    preview_resp = client.post("/api/v1/integrations/google-sheets/preview", json={
        "sheet_url": test_url
    }, headers=auth_headers)
    assert preview_resp.status_code == 200
    pdata = preview_resp.json()
    assert pdata["summary"]["total"] == 2
    assert pdata["summary"]["ready"] == 2

    # 2. Test Sync with auto_generate=True
    sync_resp = client.post("/api/v1/integrations/google-sheets/sync", json={
        "sheet_url": test_url,
        "auto_generate": True,
        "auto_dispatch": False,
    }, headers=auth_headers)
    assert sync_resp.status_code == 200
    sdata = sync_resp.json()
    assert sdata["summary"]["total_rows"] == 2
    assert sdata["summary"]["ingested"] == 2
    assert sdata["summary"]["generated"] == 2

    # 3. Test Sync again - deduplication skips existing
    sync_dup = client.post("/api/v1/integrations/google-sheets/sync", json={
        "sheet_url": test_url,
        "auto_generate": True,
    }, headers=auth_headers)
    assert sync_dup.status_code == 200
    assert sync_dup.json()["summary"]["ingested"] == 0
    assert sync_dup.json()["summary"]["duplicates_skipped"] == 2


def test_google_sheets_sync_keeps_extra_columns(client, org_auth_headers, db_session, monkeypatch):
    auth_headers = org_auth_headers
    """Columns beyond name/email/event become custom fields instead of crashing the sync."""
    import json

    from app import main, models

    csv_bytes = b"Name,Email,Grade,Team\nExtra Cols,extra.cols@test.com,A+,Blue\nNo Grade,no.grade@test.com,,Red\n"
    monkeypatch.setattr(main, "_fetch_sheet_csv_bytes", lambda url: csv_bytes)
    resp = client.post("/api/v1/integrations/google-sheets/sync", json={
        "sheet_url": "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms/edit#gid=0",
        "auto_generate": False,
        "auto_dispatch": False,
    }, headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["summary"]["ingested"] == 2

    first = db_session.query(models.Participant).filter_by(email="extra.cols@test.com").one()
    # Column names are normalised to lower case by the CSV parser.
    assert json.loads(first.attributes_json) == {"grade": "A+", "team": "Blue"}
    # An empty cell is left out rather than stored as "nan".
    second = db_session.query(models.Participant).filter_by(email="no.grade@test.com").one()
    assert json.loads(second.attributes_json) == {"team": "Red"}


def test_batch_offline_issuance_and_claim(client, org_auth_headers, db_session):
    auth_headers = org_auth_headers
    from app import models
    # 1. Create an API key
    key_resp = client.post("/api/v1/integration-keys", json={"name": "Offline Issuing Key"}, headers=auth_headers)
    assert key_resp.status_code == 200
    api_key = key_resp.json()["api_key"]

    # 2. Issue participants without emails (offline participants)
    batch_payload = {
        "participants": [
            {
                "name": "Offline Student A",
                "email": None,
                "event_name": "Physical Workshop",
                "document_type": "certificate"
            },
            {
                "name": "Offline Student B",
                "email": "",
                "event_name": "Physical Workshop",
                "document_type": "badge"
            }
        ],
        "auto_generate": True,
        "auto_dispatch": False,
    }
    batch_resp = client.post("/api/v1/credentials/batch", json=batch_payload, headers={"X-API-Key": api_key})
    assert batch_resp.status_code in (200, 202)
    data = batch_resp.json()
    assert data["accepted"] is True
    assert data["summary"]["ingested"] == 2
    assert data["summary"]["generated"] == 2

    # 3. Query participants from database and check offline status
    p_ids = data["participant_ids"]
    for pid in p_ids:
        p = db_session.query(models.Participant).filter(models.Participant.id == pid).first()
        assert p is not None
        assert p.delivery_mode == "offline"
        assert p.status == "generated_offline"
        assert p.certificate_file is not None

        # 4. Verify downloading certificate works
        down_resp = client.get(f"/certificate/{p.verify_token}/download")
        assert down_resp.status_code == 200
        assert down_resp.headers["content-type"] == "application/pdf"


def test_email_failover_to_backup_email(client, org_auth_headers, db_session, monkeypatch):
    auth_headers = org_auth_headers
    from app import main, models

    # 1. Setup a participant with primary and backup email
    user = db_session.query(models.User).filter(models.User.email == "admin@test.com").first()
    org_id = user.organization.id if user.organization else None

    verify_tok = str(uuid.uuid4())
    participant = models.Participant(
        name="Student With Bad Email",
        email="bounced@domain.invalid",
        backup_email="teamlead@company.com",
        delivery_mode="email",
        status="pending",
        verify_token=verify_tok,
        org_id=org_id,
    )
    db_session.add(participant)
    db_session.commit()
    db_session.refresh(participant)

    job_id = str(uuid.uuid4())
    job = models.EmailJob(
        id=job_id,
        owner_id=user.id,
        org_id=org_id,
        status="queued",
        total=1,
        target_participant_ids=f"[{participant.id}]",
    )
    db_session.add(job)
    db_session.commit()

    pid = participant.id
    # 2. Mock send_certificate_email and SessionLocal
    sent_emails = []

    def mock_send_email(**kwargs):
        recipient = kwargs.get("recipient_email")
        sent_emails.append(recipient)
        if "bounced@" in recipient:
            raise ConnectionError("SMTP 550 User mailbox not found / bounced")
        # Backup succeeds!

    monkeypatch.setattr(main, "send_certificate_email", mock_send_email)
    monkeypatch.setattr(main, "SessionLocal", lambda: db_session)

    # 3. Run the background job
    main._run_email_job(job_id, subject="Test Cert", message_body="Here is your cert", org_id=org_id)

    # 4. Verify failover occurred
    updated_p = db_session.query(models.Participant).filter(models.Participant.id == pid).first()
    assert updated_p.status == "dispatched_to_backup"
    assert updated_p.delivery_mode == "backup"
    assert "Dispatched to backup teamlead@company.com" in updated_p.error_message
    assert "bounced@domain.invalid" in sent_emails
    assert "teamlead@company.com" in sent_emails


def test_multi_field_document_generation(client, org_auth_headers, db_session):
    auth_headers = org_auth_headers
    from app import models
    # 1. Create an API key
    key_resp = client.post("/api/v1/integration-keys", json={"name": "Multi Field Key"}, headers=auth_headers)
    assert key_resp.status_code == 200
    api_key = key_resp.json()["api_key"]

    # 2. Issue a document with arbitrary attributes (e.g. Internship Letter)
    batch_payload = {
        "participants": [
            {
                "name": "Jane Doe",
                "email": "jane.intern@company.com",
                "document_type": "internship_letter",
                "attributes": {
                    "certificate_title": "Summer AI Internship",
                    "issue_date": "2026-11-15",
                    "issuer_name": "DeepMind Innovations",
                    "stipend": "$2,500/month",
                    "mentor": "Dr. Smith"
                }
            }
        ],
        "auto_generate": True,
        "auto_dispatch": False,
    }
    batch_resp = client.post("/api/v1/credentials/batch", json=batch_payload, headers={"X-API-Key": api_key})
    assert batch_resp.status_code in (200, 202)
    data = batch_resp.json()
    assert data["summary"]["generated"] == 1

    # 3. Check DB attributes_json
    pid = data["participant_ids"][0]
    p = db_session.query(models.Participant).filter(models.Participant.id == pid).first()
    assert p is not None
    assert p.attributes_json is not None
    assert "DeepMind Innovations" in p.attributes_json
    assert p.certificate_file is not None

    # 4. Verify public metadata endpoint returns attributes
    verify_resp = client.get(f"/api/v1/verify/{p.verify_token}")
    assert verify_resp.status_code == 200
    vdata = verify_resp.json()
    assert vdata["valid"] is True
    assert vdata["recipient"]["name"] == "Jane Doe"
    assert vdata["credential"]["document_type"] == "internship_letter"
    assert vdata["credential"]["attributes"]["issuer_name"] == "DeepMind Innovations"




def test_delete_all_participants_removes_api_event_receipts(client, org_auth_headers, db_session):
    auth_headers = org_auth_headers
    """Participants issued through the API have IntegrationEvent receipts with a
    NOT NULL foreign key; deleting all participants must remove those first."""
    import hashlib
    import uuid

    from app import models

    user = db_session.query(models.User).filter(models.User.email == "admin@test.com").first()
    org_id = user.organization.id if user.organization else None
    key = models.IntegrationKey(
        owner_id=user.id, org_id=org_id, name="Receipt Key", key_prefix="cpk_test",
        key_hash=hashlib.sha256(uuid.uuid4().bytes).hexdigest(),
    )
    job = models.EmailJob(id=str(uuid.uuid4()), owner_id=user.id, org_id=org_id, status="completed", total=1)
    participant = models.Participant(
        name="API Person", email="api.person@test.com", status="sent",
        verify_token=str(uuid.uuid4()), org_id=org_id,
    )
    db_session.add_all([key, job, participant])
    db_session.flush()
    db_session.add(models.IntegrationEvent(
        integration_key_id=key.id, source_event_id="evt-1",
        participant_id=participant.id, job_id=job.id,
    ))
    db_session.commit()

    resp = client.delete("/participants", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert db_session.query(models.IntegrationEvent).filter_by(source_event_id="evt-1").count() == 0
    assert db_session.query(models.Participant).filter_by(email="api.person@test.com").count() == 0


def test_batch_api_is_rate_limited_and_checks_the_owner(client, org_auth_headers, db_session):
    auth_headers = org_auth_headers
    """The batch endpoint uses the same key authentication as the single API:
    the per-minute limit applies and a disabled owner's key stops working."""
    from datetime import datetime

    from app import models

    api_key = client.post("/api/v1/integration-keys", json={"name": "Batch Limit Key"},
                          headers=auth_headers).json()["api_key"]
    body = {"participants": [{"name": "Nobody"}], "auto_dispatch": False}
    headers = {"X-API-Key": api_key}

    key = db_session.query(models.IntegrationKey).filter_by(name="Batch Limit Key").one()
    key.rate_window_started_at = datetime.utcnow()
    key.rate_window_count = 120
    db_session.commit()
    limited = client.post("/api/v1/credentials/batch", json=body, headers=headers)
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "60"

    key.rate_window_count = 0
    owner = db_session.query(models.User).filter_by(id=key.owner_id).one()
    owner.is_active = False
    db_session.commit()
    try:
        assert client.post("/api/v1/credentials/batch", json=body, headers=headers).status_code == 401
    finally:
        owner.is_active = True
        db_session.commit()


def test_email_job_attaches_the_pdf_when_there_is_no_local_file(client, org_auth_headers, db_session, monkeypatch):
    """On Render the storage backend is R2, so generate_certificate returns no local
    path. The email job must then attach the PDF it reads back from storage."""
    from app import main, models

    user = db_session.query(models.User).filter(models.User.email == "admin@test.com").first()
    org_id = user.organization.id
    participant = models.Participant(
        name="R2 Person", email="r2.person@example.com", status="pending",
        verify_token=str(uuid.uuid4()), org_id=org_id,
    )
    db_session.add(participant)
    db_session.commit()
    job_id = str(uuid.uuid4())
    db_session.add(models.EmailJob(
        id=job_id, owner_id=user.id, org_id=org_id, status="queued", total=1,
        target_participant_ids=f"[{participant.id}]",
    ))
    db_session.commit()
    pid = participant.id

    pdf = b"%PDF-1.4 stored in r2"

    class Store:
        def get_file(self, key):
            assert key == "certificates/r2-person.pdf"
            return pdf

    monkeypatch.setattr(main, "generate_certificate", lambda **kw: ("certificates/r2-person.pdf", ""))
    monkeypatch.setattr(main, "get_certificate_storage", lambda: Store())
    monkeypatch.setattr(main, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    sent = []
    monkeypatch.setattr(main, "send_certificate_email", lambda **kw: sent.append(kw))

    main._run_email_job(job_id, subject="Hi", message_body="Body", org_id=org_id)

    assert len(sent) == 1, db_session.query(models.Participant).get(pid).error_message
    assert sent[0]["pdf_bytes"] == pdf
    assert sent[0]["pdf_filename"].endswith(".pdf")
