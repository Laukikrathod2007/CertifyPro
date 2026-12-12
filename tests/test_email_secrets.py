"""API keys pasted into a dashboard often carry a trailing newline, and must never appear in errors."""
from unittest.mock import patch

import pytest

from app import email_service
from app.email_providers import EmailMessage, redact_secrets
from app.email_providers.brevo_provider import BrevoProvider
from app.email_providers.resend_provider import ResendProvider

BREVO_KEY = "xkeysib-0123456789abcdef0123456789abcdef-AbCdEfGh12345678"
RESEND_KEY = "re_AbCdEfGh1234567890_xyzXYZ"


@pytest.fixture
def message():
    return EmailMessage(
        to_email="to@example.com", to_name="To", subject="Hi", html_body="<p>Hi</p>",
        text_body="Hi", from_email="certificates@example.com", from_name="CertifyPro",
    )


@pytest.mark.parametrize("raw", ["key\n", "  key  ", "\tkey\r\n"])
def test_keys_from_the_environment_are_stripped(monkeypatch, raw):
    monkeypatch.setenv("BREVO_API_KEY", raw)
    monkeypatch.setenv("RESEND_API_KEY", raw)
    assert BrevoProvider().api_key == "key"
    assert ResendProvider().api_key == "key"


def test_a_key_that_is_only_whitespace_counts_as_missing(monkeypatch):
    monkeypatch.setenv("BREVO_API_KEY", " \n")
    with pytest.raises(ValueError):
        BrevoProvider()


def test_the_request_header_never_contains_a_line_break(monkeypatch, message):
    monkeypatch.setenv("BREVO_API_KEY", BREVO_KEY + "\n")
    with patch("app.email_providers.brevo_provider.requests.post") as post:
        post.return_value.status_code = 201
        post.return_value.json.return_value = {"messageId": "m1"}
        assert BrevoProvider().send_email(message).success is True
    assert post.call_args.kwargs["headers"]["api-key"] == BREVO_KEY


@pytest.mark.parametrize("secret", [BREVO_KEY, RESEND_KEY])
def test_redact_secrets_removes_keys_from_any_text(secret):
    text = f"Invalid header value: '{secret}\\n' and again {secret}"
    cleaned = redact_secrets(text)
    assert secret not in cleaned
    assert "[redacted]" in cleaned


def test_redact_secrets_leaves_ordinary_text_alone():
    text = "Brevo API error 401: unrecognised IP address"
    assert redact_secrets(text) == text


def test_a_failing_request_does_not_leak_the_brevo_key(message):
    provider = BrevoProvider(api_key=BREVO_KEY)
    with patch("app.email_providers.brevo_provider.requests.post",
               side_effect=ValueError(f"Invalid header value: '{BREVO_KEY}'")):
        result = provider.send_email(message)
    assert result.success is False
    assert BREVO_KEY not in result.error and "[redacted]" in result.error


def test_a_failing_request_does_not_leak_the_resend_key(message):
    provider = ResendProvider(api_key=RESEND_KEY)
    with patch("app.email_providers.resend_provider.requests.post",
               side_effect=ValueError(f"Bad header Bearer {RESEND_KEY}")):
        result = provider.send_email(message)
    assert result.success is False
    assert RESEND_KEY not in result.error


def test_the_sender_address_is_stripped(monkeypatch):
    sent = []

    class FakeService:
        providers = [object()]

        def __init__(self, db):
            pass

        def send_email(self, message):
            sent.append(message)
            return type("R", (), {"success": True, "provider": "brevo", "error": None})()

    monkeypatch.setattr(email_service, "DualProviderEmailService", FakeService)
    monkeypatch.setenv("SENDER_EMAIL", " certificates@example.com\n")
    email_service.send_certificate_email(
        display_name="Jane", recipient_email="jane@example.com", certificate_name="Jane",
        db=object(), pdf_path="", pdf_bytes=b"%PDF", pdf_filename="Jane.pdf",
    )
    assert sent[0].from_email == "certificates@example.com"
