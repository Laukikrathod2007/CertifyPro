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
