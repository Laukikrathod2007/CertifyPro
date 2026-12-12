"""Who may create an account: the first admin, then invitees (or anyone, if opened)."""
import pytest

PASSWORD = "Password123!"


@pytest.fixture(autouse=True)
def _no_signup_env(monkeypatch):
    for name in ("SIGNUP_INVITE_CODES", "SIGNUP_OPEN"):
        monkeypatch.delenv(name, raising=False)


def _register(client, email, **extra):
    return client.post("/auth/register", json={"email": email, "password": PASSWORD, **extra})


def test_first_account_can_always_be_created(client):
    resp = _register(client, "first@example.com")
    assert resp.status_code == 200, resp.text
    assert resp.json()["access_token"]


def test_signup_is_closed_by_default_after_the_first_account(client):
    assert _register(client, "first@example.com").status_code == 200
    resp = _register(client, "second@example.com")
    assert resp.status_code == 403
    assert "closed" in resp.json()["detail"].lower()


def test_invite_code_is_required_when_codes_are_configured(client, monkeypatch):
    monkeypatch.setenv("SIGNUP_INVITE_CODES", "alpha-code , beta-code")
    assert _register(client, "first@example.com").status_code == 200
    assert _register(client, "no.code@example.com").status_code == 403
    assert _register(client, "wrong.code@example.com", invite_code="nope").status_code == 403
    ok = _register(client, "invited@example.com", invite_code="beta-code")   # second code, surrounding spaces ignored
    assert ok.status_code == 200, ok.text
    login = client.post("/auth/login", json={"email": "invited@example.com", "password": PASSWORD})
    assert login.status_code == 200


def test_open_signup_needs_no_code(client, monkeypatch):
    monkeypatch.setenv("SIGNUP_OPEN", "true")
    assert _register(client, "first@example.com").status_code == 200
    assert _register(client, "anyone@example.com").status_code == 200


def test_an_empty_invite_code_never_matches(client, monkeypatch):
    monkeypatch.setenv("SIGNUP_INVITE_CODES", " , ,")
    assert _register(client, "first@example.com").status_code == 200
    assert _register(client, "x@example.com", invite_code="").status_code == 403


def test_registering_an_existing_email_is_a_clean_error(client, monkeypatch):
    monkeypatch.setenv("SIGNUP_OPEN", "true")
    assert _register(client, "dup@example.com").status_code == 200
    resp = _register(client, "DUP@example.com")
    assert resp.status_code == 400
    assert "already" in resp.json()["detail"].lower()


def test_setup_required_reports_the_signup_mode(client, monkeypatch):
    assert client.get("/auth/setup-required").json() == {"setup_required": True, "signup": "first_admin"}
    assert _register(client, "first@example.com").status_code == 200
    assert client.get("/auth/setup-required").json() == {"setup_required": False, "signup": "closed"}
    monkeypatch.setenv("SIGNUP_INVITE_CODES", "code")
    assert client.get("/auth/setup-required").json()["signup"] == "invite"
    monkeypatch.setenv("SIGNUP_OPEN", "true")
    assert client.get("/auth/setup-required").json()["signup"] == "open"


def test_the_first_account_still_needs_the_deployment_code_in_production(client, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_TOKEN", "deploy-secret")
    assert _register(client, "first@example.com").status_code == 403
    assert _register(client, "first@example.com", bootstrap_token="wrong").status_code == 403
    assert _register(client, "first@example.com", bootstrap_token="deploy-secret").status_code == 200


def test_invitees_do_not_need_the_deployment_code(client, monkeypatch):
    monkeypatch.setenv("SIGNUP_INVITE_CODES", "team-code")
    assert _register(client, "first@example.com").status_code == 200
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_TOKEN", "deploy-secret")
    assert _register(client, "invited@example.com", invite_code="team-code").status_code == 200


def test_new_accounts_start_without_an_organization_and_cannot_see_others_data(client, make_org_user, monkeypatch):
    """A fresh signup is walled off until it creates its own organization."""
    monkeypatch.setenv("SIGNUP_OPEN", "true")
    owner = make_org_user("owner@existing.test", "Existing Org")
    created = _register(client, "newcomer@example.com").json()
    newcomer = {"Authorization": f"Bearer {created['access_token']}"}
    assert client.get("/organizations/me", headers=newcomer).json()["organization"] is None
    assert client.get("/status", headers=newcomer).status_code == 409
    assert client.post("/organizations", json={"name": "Newcomer Org"}, headers=newcomer).status_code == 200
    assert client.get("/status", headers=newcomer).json() == []
    assert client.get("/status", headers=owner).status_code == 200
