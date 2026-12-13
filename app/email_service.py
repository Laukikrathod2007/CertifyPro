import os
from typing import Optional, Tuple
from email.message import EmailMessage as SMTPEmailMessage
from pathlib import Path
import logging

import smtplib
import ssl
from html import escape

from sqlalchemy.orm import Session
from app.email_providers import EmailMessage as ProviderEmailMessage
from app.email_providers.dual_provider_service import DualProviderEmailService

logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    """Brevo/Resend could not send the email; the message says why."""


def _resolve_pdf(pdf_path: Optional[str], pdf_bytes: Optional[bytes], pdf_filename: Optional[str]) -> Tuple[str, bytes]:
    """Return (attachment name, PDF bytes) from bytes if given, else from a local file.

    With remote storage (R2) there is no local file, so callers pass the bytes. An
    empty pdf_path must never be opened: Path("") is the current directory.
    """
    if pdf_bytes is not None:
        return pdf_filename or "certificate.pdf", pdf_bytes
    pdf_file = Path(pdf_path) if pdf_path else None
    if pdf_file is None or not pdf_file.is_file():
        raise FileNotFoundError(f"Certificate PDF not found at {pdf_path or '(no path)'}")
    return pdf_file.name, pdf_file.read_bytes()


def send_certificate_email(
    display_name: str,
    recipient_email: str,
    pdf_path: str = "",
    certificate_name: str = "",
    subject: str = None,
    message_body: str = None,
    claim_url: str = None,
    tracking_pixel_url: str = None,
    db: Session = None,
    use_legacy_smtp: bool = False,
    pdf_bytes: Optional[bytes] = None,
    pdf_filename: Optional[str] = None,
) -> str:
    """
    Send a rich HTML email with the certificate attached and a claim link.
    
    Uses dual-provider email (Brevo + Resend) by default, falls back to Gmail SMTP
    if dual-provider not configured or use_legacy_smtp=True.

    claim_url:          recipient's personal claim page (download + LinkedIn)
    tracking_pixel_url: 1x1 PNG URL for open tracking. When the email client
                        loads images, our server records the open timestamp.
    db:                 Database session for quota tracking (required for dual-provider)
    pdf_bytes:          The certificate PDF itself. Needed when storage is remote (R2),
                        because there is then no local file at pdf_path.
    pdf_filename:       Attachment name used with pdf_bytes.
    use_legacy_smtp:    Force Gmail SMTP (default: False)
    
    Returns:
        Provider name used ('brevo', 'resend', or 'gmail_smtp')
    """
    sender_email = (os.getenv("SENDER_EMAIL") or "").strip() or None
    sender_name = (os.getenv("SENDER_NAME") or "").strip() or "Certificate Team"

    if not subject:
        subject = "Your Certificate"

    if not message_body:
        message_body = "We are pleased to share your certificate. Please find it attached."

    dual_error = None
    # Try dual-provider first (unless explicitly using legacy SMTP)
    if not use_legacy_smtp and db is not None:
        try:
            result = _send_via_dual_provider(
                display_name=display_name,
                recipient_email=recipient_email,
                pdf_path=pdf_path,
                pdf_bytes=pdf_bytes,
                pdf_filename=pdf_filename,
                certificate_name=certificate_name,
                subject=subject,
                message_body=message_body,
                claim_url=claim_url,
                tracking_pixel_url=tracking_pixel_url,
                sender_email=sender_email,
                sender_name=sender_name,
                db=db,
            )
            if result:
                logger.info(f"Email sent via dual-provider: {result}")
                return result
        except Exception as e:
            dual_error = str(e) or type(e).__name__
            logger.warning(f"Dual-provider error: {dual_error}")
    if dual_error and not os.getenv("APP_PASSWORD"):
        # Gmail is not set up, so its "credentials missing" error would hide the real reason.
        raise EmailDeliveryError(dual_error)

    # Fallback to Gmail SMTP
    _send_via_smtp(
        display_name=display_name,
        recipient_email=recipient_email,
        pdf_path=pdf_path,
        pdf_bytes=pdf_bytes,
        pdf_filename=pdf_filename,
        certificate_name=certificate_name,
        subject=subject,
        message_body=message_body,
        claim_url=claim_url,
        tracking_pixel_url=tracking_pixel_url,
        sender_email=sender_email,
        sender_name=sender_name,
    )
    return "gmail_smtp"


def _send_via_dual_provider(
    display_name: str,
    recipient_email: str,
    pdf_path: str,
    certificate_name: str,
    subject: str,
    message_body: str,
    claim_url: str,
    tracking_pixel_url: str,
    sender_email: str,
    sender_name: str,
    db: Session,
    pdf_bytes: Optional[bytes] = None,
    pdf_filename: Optional[str] = None,
) -> str:
    """
    Send email via dual-provider service (Brevo/Resend).
    
    Returns:
        Provider name if successful, None if failed
    """
    service = DualProviderEmailService(db)
    
    if not service.providers:
        logger.info("No dual-provider configured, skipping")
        return None
    
    # Build HTML body
    html_body = _build_html_body(
        display_name=display_name,
        subject=subject,
        message_body=message_body,
        certificate_name=certificate_name,
        claim_url=claim_url,
        tracking_pixel_url=tracking_pixel_url,
    )
    
    # Build text body
    text_body = _build_text_body(
        display_name=display_name,
        message_body=message_body,
        certificate_name=certificate_name,
        claim_url=claim_url,
        sender_name=sender_name,
    )
    
    # Read PDF attachment
    attachment_name, pdf_data = _resolve_pdf(pdf_path, pdf_bytes, pdf_filename)
    
    # Create provider message
    message = ProviderEmailMessage(
        to_email=recipient_email,
        to_name=display_name,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        from_email=sender_email,
        from_name=sender_name,
        attachments=[(attachment_name, pdf_data, "application/pdf")],
    )
    
    # Send via dual-provider
    result = service.send_email(message)
    
    if result.success:
        return result.provider
    logger.error(f"Dual-provider send failed: {result.error}")
    raise EmailDeliveryError(result.error or "Brevo and Resend could not send this email.")


def _send_via_smtp(
    display_name: str,
    recipient_email: str,
    pdf_path: str,
    certificate_name: str,
    subject: str,
    message_body: str,
    claim_url: str,
    tracking_pixel_url: str,
    sender_email: str,
    sender_name: str,
    pdf_bytes: Optional[bytes] = None,
    pdf_filename: Optional[str] = None,
) -> None:
    """
    Legacy Gmail SMTP send (fallback).
    """
    app_password = os.getenv("APP_PASSWORD")

    if not sender_email or not app_password:
        raise RuntimeError(
            "Gmail SMTP credentials not configured. "
            "Set SENDER_EMAIL and APP_PASSWORD in .env, "
            "or configure BREVO_API_KEY/RESEND_API_KEY for dual-provider."
        )

    msg = SMTPEmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{sender_name} <{sender_email}>"
    msg["To"] = recipient_email

    # Text body
    text_body = _build_text_body(
        display_name=display_name,
        message_body=message_body,
        certificate_name=certificate_name,
        claim_url=claim_url,
        sender_name=sender_name,
    )
    msg.set_content(text_body)

    # HTML body
    html_body = _build_html_body(
        display_name=display_name,
        subject=subject,
        message_body=message_body,
        certificate_name=certificate_name,
        claim_url=claim_url,
        tracking_pixel_url=tracking_pixel_url,
    )
    msg.add_alternative(html_body, subtype="html")

    # Attach PDF
    attachment_name, pdf_data = _resolve_pdf(pdf_path, pdf_bytes, pdf_filename)
    msg.add_attachment(
        pdf_data,
        maintype="application",
        subtype="pdf",
        filename=attachment_name,
    )

    # Send via SMTP
    host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    try:
        port = int(os.getenv("SMTP_PORT", "465"))
    except ValueError as exc:
        raise RuntimeError("SMTP_PORT must be an integer.") from exc
    use_ssl = os.getenv("SMTP_USE_SSL", "true").strip().lower() in {"1", "true", "yes"}
    use_starttls = os.getenv("SMTP_USE_STARTTLS", "false").strip().lower() in {"1", "true", "yes"}
    if not host or not 1 <= port <= 65535 or use_ssl == use_starttls:
        raise RuntimeError("SMTP configuration is invalid.")

    context = ssl.create_default_context()
    server_context = (
        smtplib.SMTP_SSL(host, port, context=context, timeout=30)
        if use_ssl else smtplib.SMTP(host, port, timeout=30)
    )
    with server_context as server:
        if use_starttls:
            server.starttls(context=context)
        server.login(os.getenv("SMTP_USERNAME", sender_email).strip(), app_password)
        server.send_message(msg)


def _build_text_body(
    display_name: str,
    message_body: str,
    certificate_name: str,
    claim_url: str,
    sender_name: str,
) -> str:
    """Build plain text email body."""
    plain_body = (
        f"Dear {display_name},\n\n"
        f"{message_body}\n\n"
        f"Your certificate ({certificate_name}) is attached as a PDF.\n"
    )
    if claim_url:
        plain_body += f"\nView and share your certificate: {claim_url}\n"
    plain_body += f"\nBest regards,\n{sender_name}"
    return plain_body


def _build_html_body(
    display_name: str,
    subject: str,
    message_body: str,
    certificate_name: str,
    claim_url: str,
    tracking_pixel_url: str,
) -> str:
    """Build HTML email body."""
    html_message = escape(message_body).replace('\n', '<br/>')
    safe_subject = escape(subject)
    safe_display_name = escape(display_name)
    safe_certificate_name = escape(certificate_name)
    safe_claim_url = escape(claim_url, quote=True) if claim_url else None
    safe_tracking_pixel_url = escape(tracking_pixel_url, quote=True) if tracking_pixel_url else None

    # Claim button HTML — only shown if claim_url is provided
    claim_button_html = ""
    if safe_claim_url:
        claim_button_html = f"""
          <div style="text-align:center;margin:24px 0;">
            <a href="{safe_claim_url}"
               style="display:inline-block;padding:14px 32px;
                      background:linear-gradient(135deg,#6366f1,#a855f7);
                      color:white;text-decoration:none;border-radius:12px;
                      font-weight:700;font-size:15px;
                      box-shadow:0 4px 20px rgba(99,102,241,0.3);">
              🎓 View &amp; Share Your Certificate
            </a>
          </div>
          <p style="color:#64748b;font-size:13px;text-align:center;margin-bottom:16px;">
            Add it to your LinkedIn profile · Copy your verification link · Download PDF
          </p>"""

    html_body = f"""
    <html>
      <body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;
                   background:#F0F4FF;padding:32px 16px;">
        <div style="max-width:580px;margin:0 auto;background:#ffffff;border-radius:16px;
                    border:1px solid #E2E8F0;box-shadow:0 4px 24px rgba(0,0,0,0.08);
                    overflow:hidden;">

          <!-- Header bar -->
          <div style="background:linear-gradient(135deg,#6366f1,#a855f7);
                      padding:24px 32px;text-align:center;">
            <span style="font-size:20px;font-weight:900;color:white;letter-spacing:-0.02em;">
              CertifyPro
            </span>
          </div>

          <!-- Body -->
          <div style="padding:32px;">
            <h2 style="margin:0 0 8px;color:#1A1A2E;font-size:20px;font-weight:700;">
              {safe_subject}
            </h2>
            <p style="color:#475569;font-size:15px;margin-bottom:16px;">
              Dear <strong>{safe_display_name}</strong>,
            </p>
            <p style="color:#475569;font-size:15px;line-height:1.7;margin-bottom:16px;">
              {html_message}
            </p>

            <!-- Certificate name card -->
            <div style="margin:20px 0;padding:16px 20px;border-radius:10px;
                        background:#F8F9FF;border:1px solid #E2E8F0;">
              <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.1em;
                           color:#94a3b8;margin-bottom:4px;font-weight:700;">
                Certificate Holder
              </div>
              <div style="font-size:20px;font-weight:800;color:#1A1A2E;">
                {safe_certificate_name}
              </div>
            </div>

            {claim_button_html}

            <p style="color:#64748b;font-size:14px;line-height:1.6;">
              Your PDF certificate is also attached to this email for your records.
            </p>
          </div>

          <!-- Footer -->
          <div style="padding:20px 32px;border-top:1px solid #F1F5F9;
                      background:#FAFAFA;text-align:center;">
            <p style="color:#94a3b8;font-size:12px;margin:0;">
              Sent via <strong style="color:#6366f1;">CertifyPro</strong> ·
              Tamper-proof certificate verification
            </p>
          </div>
        </div>
        {f'<img src="{safe_tracking_pixel_url}" width="1" height="1" style="display:none;" alt="" />' if safe_tracking_pixel_url else ''}
      </body>
    </html>
    """
    return html_body


def send_account_email(to_email: str, to_name: str, subject: str, text_body: str, html_body: str, db: Session) -> str:
    """Send a plain account email (no attachment), such as a password reset link.

    Returns the provider used. Raises EmailDeliveryError when no provider is
    configured or every provider fails.
    """
    sender_email = (os.getenv("SENDER_EMAIL") or "").strip() or None
    sender_name = (os.getenv("SENDER_NAME") or "").strip() or "CertifyPro"
    service = DualProviderEmailService(db)
    if not service.providers:
        raise EmailDeliveryError("No email provider is configured.")
    result = service.send_email(
        ProviderEmailMessage(
            to_email=to_email,
            to_name=to_name or to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            from_email=sender_email,
            from_name=sender_name,
        )
    )
    if result.success:
        return result.provider
    raise EmailDeliveryError(result.error or "No provider could send this email.")
