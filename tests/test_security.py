import pytest


def test_health_and_readiness(client):
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"

    ready_resp = client.get("/ready")
    assert ready_resp.status_code == 200
    assert ready_resp.json()["status"] == "ready"


def test_security_headers_present(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "default-src 'self'" in resp.headers.get("Content-Security-Policy", "")


def test_path_traversal_guards(client, org_auth_headers):
    auth_headers = org_auth_headers
    # Attempting to read outside generated directory via /generated/{filename}
    bad_paths = [
        "../app/main.py",
        "..%2Fapp%2Fmain.py",
        "....//main.py",
        "secret.txt",
        "/etc/passwd",
    ]
    for bad in bad_paths:
        resp = client.get(f"/generated/{bad}", headers=auth_headers)
        assert resp.status_code in (404, 400)


def test_path_traversal_builtin_templates(client, auth_headers):
    # Attempting path traversal via builtin template endpoints
    bad_template_ids = [
        "../main",
        "..%2Fmain",
        "../../../../etc/passwd",
        "nonexistent_sub/something",
    ]
    for bad_id in bad_template_ids:
        resp = client.get(f"/builtin-templates/{bad_id}/preview", headers=auth_headers)
        assert resp.status_code in (400, 404)


def test_invalid_and_expired_auth_token(client):
    bad_headers = {"Authorization": "Bearer invalid.token.payload"}
    resp = client.get("/status", headers=bad_headers)
    assert resp.status_code == 401


def test_protected_routes_require_auth(client):
    protected_endpoints = [
        ("GET", "/status"),
        ("DELETE", "/participants"),
        ("GET", "/analytics"),
        ("GET", "/layout"),
        ("GET", "/builtin-templates"),
        ("GET", "/download-certificates"),
    ]
    for method, endpoint in protected_endpoints:
        if method == "GET":
            resp = client.get(endpoint)
        elif method == "DELETE":
            resp = client.delete(endpoint)
        else:
            resp = client.post(endpoint)
        assert resp.status_code == 401


import pytest as _pytest


@_pytest.mark.parametrize("env,expected", [
    ({"SENDER_EMAIL": "a@example.com", "BREVO_API_KEY": "k"}, True),     # Brevo only, as on Render
    ({"SENDER_EMAIL": "a@example.com", "RESEND_API_KEY": "k"}, True),
    ({"SENDER_EMAIL": "a@example.com", "APP_PASSWORD": "p"}, True),      # Gmail SMTP
    ({"SENDER_EMAIL": "a@example.com"}, False),                          # no way to send
    ({"BREVO_API_KEY": "k"}, False),                                     # no sender address
    ({}, False),
])
def test_health_reports_email_ready_for_any_configured_provider(client, monkeypatch, env, expected):
    for name in ("SENDER_EMAIL", "APP_PASSWORD", "BREVO_API_KEY", "RESEND_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert client.get("/health").json()["credentials_ok"] is expected
