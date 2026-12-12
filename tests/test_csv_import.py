import io
import pytest


def test_preview_import(client, org_auth_headers):
    auth_headers = org_auth_headers
    csv_content = b"Name,Email\nJohn Doe,john@test.com\nJane Smith,jane@test.com\n"
    files = {"file": ("test.csv", io.BytesIO(csv_content), "text/csv")}

    resp = client.post("/preview-import", files=files, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["summary"]["total"] == 2
    assert data["summary"]["ready"] == 2
    assert data["summary"]["invalid"] == 0
    assert len(data["sample_rows"]) == 2


def test_generate_certificates_csv_upload(client, org_auth_headers):
    auth_headers = org_auth_headers
    csv_content = b"Name,Email\nAlice Walker,alice@test.com\nBob Vance,bob@test.com\n"
    files = {"file": ("participants.csv", io.BytesIO(csv_content), "text/csv")}

    resp = client.post("/generate-certificates", files=files, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["summary"]["processed"] == 2
    assert data["summary"]["skipped"] == 0

    files_again = {"file": ("participants.csv", io.BytesIO(csv_content), "text/csv")}
    resp_dup = client.post("/generate-certificates", files=files_again, headers=auth_headers)
    assert resp_dup.status_code == 200
    data_dup = resp_dup.json()
    assert data_dup["summary"]["processed"] == 0
    assert data_dup["summary"]["skipped"] == 2
