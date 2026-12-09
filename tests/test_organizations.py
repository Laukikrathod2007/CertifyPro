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
