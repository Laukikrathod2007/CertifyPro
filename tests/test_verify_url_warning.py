"""A wrong VERIFY_BASE_URL silently breaks every QR code; the server must say so at startup."""
from app import main


def _env(monkeypatch, verify, own):
    monkeypatch.setenv("VERIFY_BASE_URL", verify)
    if own is None:
        monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    else:
        monkeypatch.setenv("RENDER_EXTERNAL_URL", own)


def test_wrong_onrender_host_is_flagged(monkeypatch):
    _env(monkeypatch, "https://certifypro.onrender.com", "https://certifypro-ylrn.onrender.com")
    warning = main.verify_base_url_warning()
    assert warning and "certifypro.onrender.com" in warning and "certifypro-ylrn.onrender.com" in warning


def test_matching_or_custom_hosts_are_fine(monkeypatch):
    _env(monkeypatch, "https://certifypro-ylrn.onrender.com", "https://certifypro-ylrn.onrender.com")
    assert main.verify_base_url_warning() is None
    _env(monkeypatch, "https://certifypro.cv", "https://certifypro-ylrn.onrender.com")
    assert main.verify_base_url_warning() is None


def test_nothing_to_compare_outside_render(monkeypatch):
    _env(monkeypatch, "http://localhost:8000", None)
    assert main.verify_base_url_warning() is None
