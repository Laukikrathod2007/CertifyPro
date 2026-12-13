"""The certificate and account emails share one branded layout."""
import re

from app import email_service as es


def _cert(monkeypatch, site="https://certifypro.example", claim="https://certifypro.example/claim/t1", name="Aayush Deshpande"):
    if site is None:
        monkeypatch.delenv("VERIFY_BASE_URL", raising=False)
    else:
        monkeypatch.setenv("VERIFY_BASE_URL", site)
    return es._build_html_body(name, "Your certificate is here", "Thanks for coming.\nSee you next year.", name, claim, "https://certifypro.example/track/open/t1")


def test_layout_is_flat_brand_colours_without_gradients_or_emoji(monkeypatch):
    html = _cert(monkeypatch)
    assert "gradient" not in html.lower() and "box-shadow" not in html
    assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", html)  # no emoji
    assert "#0d0b0a" in html and "#f1ece4" in html
    assert "6366f1" not in html.lower() and "a855f7" not in html.lower()


def test_content_is_escaped_and_the_claim_button_links_to_the_claim_page(monkeypatch):
    html = _cert(monkeypatch, name="<script>alert(1)</script>")
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert 'href="https://certifypro.example/claim/t1"' in html
    assert "Thanks for coming.<br/>See you next year." in html


def test_no_claim_url_means_no_button(monkeypatch):
    html = _cert(monkeypatch, claim=None)
    assert "View and share your certificate" not in html


def test_logo_needs_an_https_site_address(monkeypatch):
    assert "/landing/assets/img/logo-light-128.png" in _cert(monkeypatch)
    assert "logo-light-128.png" not in _cert(monkeypatch, site="http://localhost:8000")
    assert "logo-light-128.png" not in _cert(monkeypatch, site=None)


def test_tracking_pixel_is_kept(monkeypatch):
    assert 'src="https://certifypro.example/track/open/t1"' in _cert(monkeypatch)


def test_account_emails_use_the_same_layout():
    html = es.build_branded_email(
        heading="Choose a new password", label="Account recovery", greeting="Hi Fay,", body_html="Use the button.",
        button_url="https://certifypro.example/reset-password?token=x", button_text="Reset password",
        notes=["Ignore this if it was not you."], preheader="Reset link",
    )
    assert "Account recovery" in html and "Reset password" in html and "gradient" not in html.lower()
    assert 'href="https://certifypro.example/reset-password?token=x"' in html
