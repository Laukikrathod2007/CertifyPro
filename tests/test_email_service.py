"""How certificate emails get their PDF attachment."""
import pytest

from app import email_service


def test_pdf_bytes_are_used_when_given(tmp_path):
    name, data = email_service._resolve_pdf("", b"%PDF bytes", "Jane_cert.pdf")
    assert (name, data) == ("Jane_cert.pdf", b"%PDF bytes")


def test_local_file_is_read_when_no_bytes(tmp_path):
    pdf = tmp_path / "Local.pdf"
    pdf.write_bytes(b"%PDF local")
    assert email_service._resolve_pdf(str(pdf), None, None) == ("Local.pdf", b"%PDF local")


@pytest.mark.parametrize("path", ["", None])
def test_empty_path_is_an_error_not_the_current_directory(path):
    """Path("") is the current directory; it used to be opened as if it were the PDF."""
    with pytest.raises(FileNotFoundError):
        email_service._resolve_pdf(path, None, None)


def test_missing_file_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        email_service._resolve_pdf(str(tmp_path / "nope.pdf"), None, None)


def test_dual_provider_attaches_the_pdf_bytes(monkeypatch):
    """With R2 there is no local file: the PDF bytes go to the email provider."""
    sent = []

    class FakeService:
        providers = [object()]

        def __init__(self, db):
            pass

        def send_email(self, message):
            sent.append(message)
            return type("R", (), {"success": True, "provider": "brevo", "error": None})()

    monkeypatch.setattr(email_service, "DualProviderEmailService", FakeService)
    monkeypatch.setenv("SENDER_EMAIL", "certificates@example.com")
    provider = email_service.send_certificate_email(
        display_name="Jane", recipient_email="jane@example.com", certificate_name="Jane",
        db=object(), pdf_path="", pdf_bytes=b"%PDF r2", pdf_filename="Jane.pdf",
    )
    assert provider == "brevo"
    assert sent[0].attachments == [("Jane.pdf", b"%PDF r2", "application/pdf")]


def _fake_service(success, error=None, provider="brevo"):
    class FakeService:
        providers = [object()]

        def __init__(self, db):
            pass

        def send_email(self, message):
            return type("R", (), {"success": success, "provider": provider, "error": error})()

    return FakeService


def _send(**extra):
    return email_service.send_certificate_email(
        display_name="Jane", recipient_email="jane@example.com", certificate_name="Jane",
        db=object(), pdf_path="", pdf_bytes=b"%PDF", pdf_filename="Jane.pdf", **extra,
    )


def test_a_provider_failure_is_reported_as_itself_not_as_missing_gmail(monkeypatch):
    """When Brevo/Resend reject the email and Gmail is not set up, the organizer must see why."""
    monkeypatch.setattr(email_service, "DualProviderEmailService",
                        _fake_service(False, "Brevo API error 401: unrecognised IP address"))
    monkeypatch.setenv("SENDER_EMAIL", "certificates@example.com")
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    with pytest.raises(email_service.EmailDeliveryError) as err:
        _send()
    assert "401" in str(err.value) and "unrecognised IP" in str(err.value)
    assert "Gmail" not in str(err.value)


def test_an_unexpected_provider_error_is_also_reported(monkeypatch):
    class Exploding:
        providers = [object()]

        def __init__(self, db):
            pass

        def send_email(self, message):
            raise ConnectionError("network unreachable")

    monkeypatch.setattr(email_service, "DualProviderEmailService", Exploding)
    monkeypatch.setenv("SENDER_EMAIL", "certificates@example.com")
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    with pytest.raises(email_service.EmailDeliveryError, match="network unreachable"):
        _send()


def test_gmail_is_still_the_fallback_when_it_is_configured(monkeypatch):
    monkeypatch.setattr(email_service, "DualProviderEmailService", _fake_service(False, "Brevo API error 500"))
    monkeypatch.setenv("SENDER_EMAIL", "certificates@example.com")
    monkeypatch.setenv("APP_PASSWORD", "app-password")
    monkeypatch.setattr(email_service, "_send_via_smtp", lambda **kw: None)
    assert _send() == "gmail_smtp"


def test_with_nothing_configured_the_gmail_message_remains(monkeypatch):
    class NoProviders:
        providers = []

        def __init__(self, db):
            pass

    monkeypatch.setattr(email_service, "DualProviderEmailService", NoProviders)
    monkeypatch.setenv("SENDER_EMAIL", "certificates@example.com")
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="credentials not configured"):
        _send()
