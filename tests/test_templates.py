import io
import pytest
from PIL import Image


def _create_test_image_bytes():
    buf = io.BytesIO()
    img = Image.new("RGBA", (100, 100), color=(255, 0, 0, 255))
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()


def _ensure_org(client, headers):
    if client.get("/organizations/me", headers=headers).json().get("organization") is None:
        resp = client.post("/organizations", json={"name": "Template Org"}, headers=headers)
        assert resp.status_code == 200, resp.text


def test_builtin_templates_flow(client, auth_headers):
    _ensure_org(client, auth_headers)
    # 1. List templates
    resp = client.get("/builtin-templates", headers=auth_headers)
    assert resp.status_code == 200
    templates = resp.json()
    assert isinstance(templates, list)
    assert len(templates) > 0
    first_id = templates[0]["id"]

    # 2. Preview template thumbnail
    preview_resp = client.get(f"/builtin-templates/{first_id}/preview", headers=auth_headers)
    assert preview_resp.status_code == 200
    assert preview_resp.headers["content-type"] == "image/png"
    assert len(preview_resp.content) > 100

    # 3. Non-existent template preview returns 404
    missing_resp = client.get("/builtin-templates/nonexistent_xyz/preview", headers=auth_headers)
    assert missing_resp.status_code == 404

    # 4. Activate template
    use_resp = client.post(f"/builtin-templates/{first_id}/use", headers=auth_headers)
    assert use_resp.status_code == 200
    assert use_resp.json()["template_set"] is True


def test_builtin_template_invalid_use(client, auth_headers):
    _ensure_org(client, auth_headers)
    missing_use = client.post("/builtin-templates/nonexistent_xyz/use", headers=auth_headers)
    assert missing_use.status_code == 404


def test_template_config_endpoints(client, auth_headers):
    # 1. GET template config
    get_cfg = client.get("/template-config", headers=auth_headers)
    assert get_cfg.status_code == 200
    cfg = get_cfg.json()
    assert "x_ratio" in cfg
    assert "y_ratio" in cfg

    # 2. POST template config
    post_cfg = client.post("/template-config", json={
        "x_ratio": 0.6,
        "y_ratio": 0.4,
        "font_size": 28,
        "color": "#ff0000",
        "sample_name": "Test Sample"
    }, headers=auth_headers)
    assert post_cfg.status_code == 200
    res = post_cfg.json()
    assert res["status"] == "ok"
    assert res["config"]["x_ratio"] == 0.6


def test_custom_template_upload_and_delete(client, auth_headers):
    _ensure_org(client, auth_headers)
    img_bytes = _create_test_image_bytes()
    files = {"file": ("custom_cert.png", io.BytesIO(img_bytes), "image/png")}

    # 1. Upload custom template
    upload_resp = client.post("/upload-template", files=files, headers=auth_headers)
    assert upload_resp.status_code == 200
    assert upload_resp.json()["status"] == "ok"

    # 2. Preview template
    preview_resp = client.get("/template-preview", headers=auth_headers)
    assert preview_resp.status_code == 200
    assert preview_resp.headers["content-type"] == "image/png"

    # 3. Delete template
    del_resp = client.delete("/template", headers=auth_headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "ok"


class _MemoryStorage:
    def __init__(self):
        self.files = {}

    def save_file(self, key, content, content_type="application/octet-stream"):
        self.files[key] = content
        return key

    def get_file(self, key):
        if key not in self.files:
            raise FileNotFoundError(key)
        return self.files[key]

    def delete_file(self, key):
        if key not in self.files:
            raise FileNotFoundError(key)
        del self.files[key]


def test_custom_template_survives_lost_local_disk(client, auth_headers, db_session, monkeypatch):
    """An ephemeral disk (Render free) loses the local copy; storage restores it."""
    from app import main, models, org_templates

    storage = _MemoryStorage()
    monkeypatch.setattr(org_templates, "get_certificate_storage", lambda: storage)

    user = db_session.query(models.User).filter(models.User.email == "admin@test.com").first()
    org = user.organization
    if org is None:
        org = models.Organization(name="Template Org", slug="template-org", owner_id=user.id)
        db_session.add(org)
        db_session.commit()

    files = {"file": ("custom_cert.png", io.BytesIO(_create_test_image_bytes()), "image/png")}
    assert client.post("/upload-template", files=files, headers=auth_headers).status_code == 200

    db_session.refresh(org)
    assert org.template_storage_key == f"templates/org_{org.id}/certificate.png"
    stored = storage.files[org.template_storage_key]

    # Simulate a restart that wiped the local filesystem.
    local_copy = main.DATA_DIR / "templates" / org.custom_template_filename
    local_copy.unlink()

    preview = client.get("/template-preview", headers=auth_headers)
    assert preview.status_code == 200
    assert preview.content == stored
    assert local_copy.exists()

    assert client.delete("/template", headers=auth_headers).status_code == 200
    assert storage.files == {}
    db_session.refresh(org)
    assert org.template_storage_key is None


def test_builtin_template_is_saved_for_the_organization(client, auth_headers, db_session, monkeypatch):
    """Choosing a built-in design stores it per organization, so it survives a wiped disk."""
    from app import main, models, org_templates

    storage = _MemoryStorage()
    monkeypatch.setattr(org_templates, "get_certificate_storage", lambda: storage)
    _ensure_org(client, auth_headers)

    template_id = client.get("/builtin-templates", headers=auth_headers).json()[0]["id"]
    shared_before = main.TEMPLATE_PATH.read_bytes() if main.TEMPLATE_PATH.exists() else None

    resp = client.post(f"/builtin-templates/{template_id}/use", headers=auth_headers)
    assert resp.status_code == 200

    org = db_session.query(models.User).filter(models.User.email == "admin@test.com").first().organization
    db_session.refresh(org)
    assert org.template_storage_key == f"templates/org_{org.id}/certificate.png"
    assert org.template_storage_key in storage.files
    # The shared default background is left alone.
    shared_after = main.TEMPLATE_PATH.read_bytes() if main.TEMPLATE_PATH.exists() else None
    assert shared_after == shared_before

    # Simulate a restart that wiped the local disk; the design comes back from storage.
    (main.DATA_DIR / "templates" / org.custom_template_filename).unlink()
    preview = client.get("/template-preview", headers=auth_headers)
    assert preview.status_code == 200
    assert preview.content == storage.files[org.template_storage_key]


def test_builtin_template_requires_an_organization(client, db_session):
    """An account without an organization cannot change any shared template."""
    from app import auth, models

    user = models.User(email="no-org@test.com", hashed_password=auth.hash_password("Password123!"))
    db_session.add(user)
    db_session.commit()
    token = auth.create_access_token(user.email)
    resp = client.post("/builtin-templates/participation_minimal/use",
                       headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 409


def test_one_organizations_template_does_not_affect_another(client, make_org_user, monkeypatch):
    """Uploading or deleting a template changes only that organization, never the
    shared default or another organization's preview."""
    from app import main, org_templates

    storage = _MemoryStorage()
    monkeypatch.setattr(org_templates, "get_certificate_storage", lambda: storage)
    headers_a = make_org_user("owner.a@tenant.test", "Tenant A")
    headers_b = make_org_user("owner.b@tenant.test", "Tenant B")

    def shared_state():
        return main.TEMPLATE_PATH.read_bytes() if main.TEMPLATE_PATH.exists() else None

    shared_before = shared_state()
    preview_b_before = client.get("/template-preview", headers=headers_b)

    files = {"file": ("a.png", io.BytesIO(_create_test_image_bytes()), "image/png")}
    assert client.post("/upload-template", files=files, headers=headers_a).status_code == 200
    assert client.get("/template-preview", headers=headers_a).status_code == 200

    preview_b_after = client.get("/template-preview", headers=headers_b)
    assert preview_b_after.status_code == preview_b_before.status_code
    assert preview_b_after.content == preview_b_before.content
    assert shared_state() == shared_before

    assert client.delete("/template", headers=headers_a).status_code == 200
    assert shared_state() == shared_before


def test_upload_template_requires_an_organization(client, db_session):
    from app import auth, models

    user = models.User(email="no-org-upload@test.com", hashed_password=auth.hash_password("Password123!"))
    db_session.add(user)
    db_session.commit()
    headers = {"Authorization": f"Bearer {auth.create_access_token(user.email)}"}
    files = {"file": ("x.png", io.BytesIO(_create_test_image_bytes()), "image/png")}
    assert client.post("/upload-template", files=files, headers=headers).status_code == 409
