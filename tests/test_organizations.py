import pytest
from app import models
from app.auth import create_access_token


def test_organization_and_layout_isolation(client, auth_headers, db_session):
    # 1. Check organization me (initially no org)
    me_resp = client.get("/organizations/me", headers=auth_headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["organization"] is None
    assert me_resp.json()["setup_required"] is True

    # 2. Create organization
    org_resp = client.post("/organizations", json={
        "name": "Acme Academy",
        "slug": "acme-academy",
        "website": "https://acme.org"
    }, headers=auth_headers)
    assert org_resp.status_code == 200
    org_data = org_resp.json()
    assert org_data["name"] == "Acme Academy"
    assert org_data["slug"] == "acme-academy"

    # 3. Prevent duplicate organization creation for same user
    dup_org_resp = client.post("/organizations", json={
        "name": "Duplicate Org",
        "slug": "duplicate-org"
    }, headers=auth_headers)
    assert dup_org_resp.status_code == 400
    assert "already have an organization" in dup_org_resp.json()["detail"]

    # 4. Update organization details via PUT /organizations/me
    update_resp = client.put("/organizations/me", json={
        "name": "Acme Global Academy",
        "slug": "acme-global",
        "website": "https://acme-global.org"
    }, headers=auth_headers)
    assert update_resp.status_code == 200
    updated_data = update_resp.json()
    assert updated_data["name"] == "Acme Global Academy"
    assert updated_data["slug"] == "acme-global"

    # 5. Post a custom layout
    custom_layout = {
        "version": 2,
        "name_x": 0.55,
        "name_y": 0.45,
        "font_size": 0.05,
        "font_family": "Helvetica-Bold",
        "color": "#123456",
        "max_width": 0.8
    }
    layout_resp = client.post("/layout", json=custom_layout, headers=auth_headers)
    assert layout_resp.status_code == 200
    assert layout_resp.json()["layout"]["color"] == "#123456"

    # 6. Get layout returns the organization's custom layout
    get_layout_resp = client.get("/layout", headers=auth_headers)
    assert get_layout_resp.status_code == 200
    fetched_layout = get_layout_resp.json()
    assert fetched_layout["name_x"] == 0.55
    assert fetched_layout["name_y"] == 0.45
    assert fetched_layout["color"] == "#123456"


def test_organization_validation_and_unauthorized(client):
    # Unauthenticated access to /organizations endpoints
    assert client.get("/organizations/me").status_code == 401
    assert client.post("/organizations", json={"name": "Org"}).status_code == 401
    assert client.put("/organizations/me", json={"name": "Org"}).status_code == 401


def test_update_org_without_creation_returns_404(client, db_session):
    # Register a new user directly in DB with no organization
    user_no_org = models.User(
        email="noorg_user@test.com",
        hashed_password="fakehash123",
        full_name="No Org User"
    )
    db_session.add(user_no_org)
    db_session.commit()

    token = create_access_token(user_no_org.email)
    user_headers = {"Authorization": f"Bearer {token}"}

    put_resp = client.put("/organizations/me", json={"name": "New Name"}, headers=user_headers)
    assert put_resp.status_code == 404
    assert "No organization found" in put_resp.json()["detail"]


def test_organization_slug_uniqueness_conflict(client, auth_headers, db_session):
    # Create current user's organization first
    client.post("/organizations", json={
        "name": "My Primary Org",
        "slug": "my-primary-org"
    }, headers=auth_headers)

    # Create another organization directly in DB
    other_user = models.User(
        email="other_admin@test.com",
        hashed_password="fakehash123",
        full_name="Other Admin"
    )
    db_session.add(other_user)
    db_session.commit()

    other_org = models.Organization(
        name="Beta Corp",
        slug="beta-corp",
        owner_id=other_user.id
    )
    db_session.add(other_org)
    db_session.commit()

    # User's org tries to update slug to beta-corp (already taken by other_org)
    conflict_put = client.put("/organizations/me", json={
        "name": "My Primary Org Renamed",
        "slug": "beta-corp"
    }, headers=auth_headers)
    assert conflict_put.status_code == 400
    assert "Slug already taken" in conflict_put.json()["detail"]


def test_layouts_are_separate_per_organization(client, make_org_user):
    """Saving a layout changes only that organization; the shared layout.json
    default and other organizations are untouched."""
    from app import certificate_generator

    def shared_file():
        path = certificate_generator.LAYOUT_PATH
        return path.read_bytes() if path.exists() else None

    headers_a = make_org_user("layout.a@tenant.test", "Layout A")
    headers_b = make_org_user("layout.b@tenant.test", "Layout B")
    shared_before = shared_file()
    layout_b_before = client.get("/layout", headers=headers_b).json()

    resp = client.post("/layout", json={"name_x": 0.31, "name_y": 0.62, "color": "#ab12cd"}, headers=headers_a)
    assert resp.status_code == 200, resp.text

    layout_a = client.get("/layout", headers=headers_a).json()
    assert (layout_a["name_x"], layout_a["name_y"], layout_a["color"]) == (0.31, 0.62, "#ab12cd")
    assert client.get("/layout", headers=headers_b).json() == layout_b_before
    assert shared_file() == shared_before


def test_saving_a_layout_requires_an_organization(client, db_session):
    from app import auth, models

    user = models.User(email="no-org-layout@test.com", hashed_password=auth.hash_password("Password123!"))
    db_session.add(user)
    db_session.commit()
    headers = {"Authorization": f"Bearer {auth.create_access_token(user.email)}"}
    assert client.post("/layout", json={"name_x": 0.5}, headers=headers).status_code == 409


def test_accounts_without_an_organization_cannot_touch_organizer_data(client, org_auth_headers, db_session):
    """Org-less accounts used to share the rows whose org_id is NULL. Every
    route that reads or changes organizer data now refuses them with 409."""
    from app import auth, models

    user = models.User(email="orphan@test.com", hashed_password=auth.hash_password("Password123!"))
    db_session.add(user)
    db_session.commit()
    orphan = {"Authorization": f"Bearer {auth.create_access_token(user.email)}"}

    reads = ["/status", "/analytics", "/layout", "/email-quota", "/download-certificates",
             "/api/v1/integration-keys", "/preview?name=Someone"]
    writes = [("/generate-pending", None), ("/send-emails", None), ("/reset-status", None),
              ("/retry-failed", None), ("/preview-live", {"name": "x"}),
              ("/api/v1/integration-keys", {"name": "k"}), ("/participants/1/revoke", None)]
    for path in reads:
        assert client.get(path, headers=orphan).status_code == 409, path
    for path, body in writes:
        resp = client.post(path, json=body, headers=orphan) if body is not None else client.post(path, headers=orphan)
        assert resp.status_code == 409, path
    assert client.delete("/participants", headers=orphan).status_code == 409

    # Account-level routes still work, so the screen can send them to organization setup.
    assert client.get("/auth/me", headers=orphan).status_code == 200
    assert client.get("/organizations/me", headers=orphan).json()["organization"] is None
    assert client.post("/organizations", json={"name": "Orphan Org"}, headers=orphan).status_code == 200
    assert client.get("/status", headers=orphan).status_code == 200
