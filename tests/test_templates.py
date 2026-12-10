import io
import pytest
from PIL import Image


def _create_test_image_bytes():
    buf = io.BytesIO()
    img = Image.new("RGBA", (100, 100), color=(255, 0, 0, 255))
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()


def test_builtin_templates_flow(client, auth_headers):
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
    from app import main, models

    storage = _MemoryStorage()
    monkeypatch.setattr(main, "get_certificate_storage", lambda: storage)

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
