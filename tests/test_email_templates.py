"""Organizations choose one of several certificate email designs."""
import json
import uuid
from datetime import datetime

import pytest

from app import email_service as es
from app import email_templates, main, models


def _headers(make_org_user, label):
    return make_org_user(f"tpl.{label}@tenant.test", f"Template {label}")


def test_every_design_renders_with_its_own_colours():
    seen = set()
    for key, theme in email_templates.TEMPLATES.items():
        html = es.build_branded_email(heading="H", label="L", greeting="G", body_html="B", holder_label="Issued to",
                                      holder_value="Fay", button_url="https://x.test/c", button_text="Open", template=key)
        assert theme["ground"] in html and theme["card"] in html and theme["button_bg"] in html
        assert "gradient" not in html.lower()
        seen.add(html)
    assert len(seen) == len(email_templates.TEMPLATES)


def test_amber_has_an_accent_edge_and_midnight_does_not():
    kwargs = dict(heading="H", label="L", greeting="G", body_html="B")
    assert 'height="4"' in es.build_branded_email(template="amber", **kwargs)
    assert 'height="4"' not in es.build_branded_email(template="midnight", **kwargs)


def test_unknown_design_falls_back_to_the_default():
    assert email_templates.normalize("nope") == "midnight"
    assert email_templates.normalize(None) == "midnight"
    assert email_templates.normalize(" IVORY ") == "ivory"


def test_list_and_choose_a_design(client, make_org_user):
    headers = _headers(make_org_user, "pick")
    listing = client.get("/email-templates", headers=headers).json()
    assert [t["id"] for t in listing["templates"]] == list(email_templates.TEMPLATES)
    assert listing["selected"] == "midnight"
    assert all(t["swatch"]["ground"] for t in listing["templates"])

    assert client.put("/email-template", json={"template": "ivory"}, headers=headers).json() == {"selected": "ivory"}
    assert client.get("/email-templates", headers=headers).json()["selected"] == "ivory"
    assert client.put("/email-template", json={"template": "neon"}, headers=headers).status_code == 400
    assert client.get("/email-templates", headers=headers).json()["selected"] == "ivory"


def test_each_organization_keeps_its_own_design(client, make_org_user):
    a, b = _headers(make_org_user, "a"), _headers(make_org_user, "b")
    client.put("/email-template", json={"template": "amber"}, headers=a)
    assert client.get("/email-templates", headers=a).json()["selected"] == "amber"
    assert client.get("/email-templates", headers=b).json()["selected"] == "midnight"


def test_design_routes_need_sign_in(client):
    assert client.get("/email-templates").status_code in (401, 403)
    assert client.put("/email-template", json={"template": "ivory"}).status_code in (401, 403)
    assert client.post("/email-preview", json={}).status_code in (401, 403)


def test_preview_is_the_real_email_for_the_chosen_design_and_is_escaped(client, make_org_user):
    headers = _headers(make_org_user, "prev")
    r = client.post("/email-preview", headers=headers, json={
        "template": "minimal", "subject": "Well done <b>", "message_body": "Line one\nLine two", "name": "Fay <i>Forgot",
    })
    assert r.status_code == 200
    html = r.json()["html"]
    assert r.json()["template"] == "minimal"
    assert "#ffffff" in html and "Well done &lt;b&gt;" in html and "Fay &lt;i&gt;Forgot" in html
    assert "<b>" not in html.split("<body")[1]
    assert "Line one<br/>Line two" in html
    # previewing does not change the saved choice
    assert client.get("/email-templates", headers=headers).json()["selected"] == "midnight"
    # without a template it previews the saved one
    client.put("/email-template", json={"template": "amber"}, headers=headers)
    assert client.post("/email-preview", headers=headers, json={}).json()["template"] == "amber"


def test_sending_uses_the_organizations_design(client, db_session, make_org_user, monkeypatch):
    headers = _headers(make_org_user, "send")
    user = db_session.query(models.User).filter_by(email="tpl.send@tenant.test").one()
    org_id = user.organization.id
    client.put("/email-template", json={"template": "ivory"}, headers=headers)
    person = models.Participant(name="Fay Forgot", email="fay@example.com", status="failed", verify_token=str(uuid.uuid4()),
                                org_id=org_id, created_at=datetime.utcnow())
    db_session.add(person)
    db_session.commit()
    captured = []
    monkeypatch.setattr(main, "generate_certificate", lambda **kw: ("certificates/x.pdf", ""))
    monkeypatch.setattr(main, "_email_pdf_args", lambda *a, **k: {"pdf_path": "", "pdf_bytes": b"%PDF", "pdf_filename": "x.pdf"})
    monkeypatch.setattr(main, "send_certificate_email", lambda **kw: captured.append(kw) or "brevo")
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    assert client.post("/retry-failed", headers=headers).status_code == 200
    assert [kw["email_template"] for kw in captured] == ["ivory"]


def test_certificate_email_uses_the_chosen_design_end_to_end():
    html = es._build_html_body("Fay", "Hi", "Body", "Fay", "https://x.test/claim/t", None, email_template="amber")
    assert "#ffc86b" in html and "#0d0b0a" in html
