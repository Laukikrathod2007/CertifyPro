import pytest


def test_auth_flow(client):
    setup_resp = client.get("/auth/setup-required")
    assert setup_resp.status_code == 200

    bad_login = client.post("/auth/login", json={
        "email": "nonexistent@test.com",
        "password": "WrongPassword!"
    })
    assert bad_login.status_code == 401

    unauth = client.get("/status")
    assert unauth.status_code == 401


def test_auth_me_with_token(client, auth_headers):
    resp = client.get("/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "admin@test.com"
    assert data["is_active"] is True
