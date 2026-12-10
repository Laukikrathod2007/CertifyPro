"""Production startup checks in app.main._validate_production_configuration."""
import pytest

from app import main

_KEYS = (
    "ENVIRONMENT", "RENDER", "SENDER_EMAIL", "VERIFY_BASE_URL", "APP_PASSWORD",
    "BREVO_API_KEY", "RESEND_API_KEY", "STORAGE_BACKEND", "SMTP_PORT",
    "SMTP_USE_SSL", "SMTP_USE_STARTTLS",
)


@pytest.fixture
def prod_env(monkeypatch):
    for key in _KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SENDER_EMAIL", "certificates@example.com")
    monkeypatch.setenv("VERIFY_BASE_URL", "https://certifypro.example.com")
    return monkeypatch


def test_api_provider_is_enough_without_gmail_password(prod_env):
    prod_env.setenv("BREVO_API_KEY", "test-key")
    main._validate_production_configuration()


def test_requires_some_email_provider(prod_env):
    with pytest.raises(RuntimeError, match="email provider"):
        main._validate_production_configuration()


def test_render_requires_r2_storage(prod_env):
    prod_env.setenv("RENDER", "true")
    prod_env.setenv("RESEND_API_KEY", "test-key")
    with pytest.raises(RuntimeError, match="STORAGE_BACKEND=r2"):
        main._validate_production_configuration()
    prod_env.setenv("STORAGE_BACKEND", "r2")
    main._validate_production_configuration()


def test_requires_https_verify_url(prod_env):
    prod_env.setenv("BREVO_API_KEY", "test-key")
    prod_env.setenv("VERIFY_BASE_URL", "http://insecure.example.com")
    with pytest.raises(RuntimeError, match="HTTPS"):
        main._validate_production_configuration()
