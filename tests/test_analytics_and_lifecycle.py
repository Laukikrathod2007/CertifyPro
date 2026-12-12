import uuid
from datetime import datetime
import pytest
from app import models


def _org_id(db_session):
    user = db_session.query(models.User).filter(models.User.email == "admin@test.com").first()
    return user.organization.id


def test_participant_lifecycle_and_tracking(client, org_auth_headers, db_session):
    auth_headers = org_auth_headers
    token = str(uuid.uuid4())
    participant = models.Participant(
        name="Lifecycle User",
        display_name="Lifecycle User",
        email="lifecycle@test.com",
        status="sent",
        verify_token=token,
        event_name="AI Workshop",
        created_at=datetime.utcnow(),
        org_id=_org_id(db_session),
    )
    db_session.add(participant)
    db_session.commit()
    p_id = participant.id

    # 1. Track email open via tracking pixel
    track_resp = client.get(f"/track/open/{token}")
    assert track_resp.status_code == 200
    assert track_resp.headers["content-type"] == "image/png"
    assert len(track_resp.content) == 67  # 1x1 PNG size

    db_session.refresh(participant)
    assert participant.email_opened_at is not None

    # 2. Check analytics endpoint
    analytics_resp = client.get("/analytics", headers=auth_headers)
    assert analytics_resp.status_code == 200
    analytics_data = analytics_resp.json()
    assert "summary" in analytics_data
    assert analytics_data["summary"]["email_opened"] >= 1

    # 3. Revoke participant
    revoke_resp = client.post(f"/participants/{p_id}/revoke", headers=auth_headers)
    assert revoke_resp.status_code == 200
    db_session.refresh(participant)
    assert participant.is_revoked is True

    # 4. Restore participant
    restore_resp = client.post(f"/participants/{p_id}/restore", headers=auth_headers)
    assert restore_resp.status_code == 200
    db_session.refresh(participant)
    assert participant.is_revoked is False

    # 5. Set expiry
    expiry_resp = client.post(f"/participants/{p_id}/expiry", json={
        "expires_at": "2030-01-01",
        "event_name": "AI Workshop Advanced"
    }, headers=auth_headers)
    assert expiry_resp.status_code == 200
    db_session.refresh(participant)
    assert participant.expires_at is not None
    assert participant.event_name == "AI Workshop Advanced"


def test_tracking_nonexistent_token_returns_pixel(client):
    # Missing tracking tokens should still return the transparent 1x1 pixel without throwing 500
    fake_token = str(uuid.uuid4())
    track_resp = client.get(f"/track/open/{fake_token}")
    assert track_resp.status_code == 200
    assert track_resp.headers["content-type"] == "image/png"
    assert len(track_resp.content) == 67


def test_lifecycle_nonexistent_participant_returns_404(client, org_auth_headers):
    auth_headers = org_auth_headers
    fake_id = 999999
    assert client.post(f"/participants/{fake_id}/revoke", headers=auth_headers).status_code == 404
    assert client.post(f"/participants/{fake_id}/restore", headers=auth_headers).status_code == 404
    assert client.post(f"/participants/{fake_id}/expiry", json={"expires_at": "2030-01-01"}, headers=auth_headers).status_code == 404


def test_reset_status_endpoint(client, org_auth_headers, db_session):
    auth_headers = org_auth_headers
    p = models.Participant(
        name="Reset Test",
        display_name="Reset Test",
        email="reset@test.com",
        status="sent",
        created_at=datetime.utcnow(),
        org_id=_org_id(db_session),
    )
    db_session.add(p)
    db_session.commit()

    reset_resp = client.post("/reset-status", headers=auth_headers)
    assert reset_resp.status_code == 200
    db_session.refresh(p)
    assert p.status == "pending"
