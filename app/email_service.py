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
from app import email_templates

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
    email_template: Optional[str] = None,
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
                email_template=email_template,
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
        email_template=email_template,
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
    email_template: Optional[str] = None,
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
        email_template=email_template,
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
    email_template: Optional[str] = None,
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
        email_template=email_template,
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


_SERIF = "Newsreader, 'Iowan Old Style', Georgia, 'Times New Roman', serif"
_SANS = "Switzer, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
_MONO = "'JetBrains Mono', 'SFMono-Regular', Menlo, Consolas, monospace"


def _site_base() -> str:
    """Public https address used for the logo image; empty when not configured."""
    site = (os.getenv("VERIFY_BASE_URL") or "").strip().rstrip("/")
    return site if site.startswith("https://") else ""


def build_branded_email(
    *,
    heading: str,
    label: str,
    greeting: str,
    body_html: str,
    holder_label: Optional[str] = None,
    holder_value: Optional[str] = None,
    button_url: Optional[str] = None,
    button_text: Optional[str] = None,
    notes: Optional[list] = None,
    preheader: str = "",
    tracking_pixel_url: Optional[str] = None,
    template: Optional[str] = None,
) -> str:
    """One CertifyPro email layout for every message the product sends.

    `template` picks the design (see app/email_templates.py). Built from tables
    with inline styles and explicit background colours so it renders the same in
    Gmail, Outlook and Apple Mail, light or dark mode. All caller text must
    already be HTML-escaped.
    """
    t = email_templates.get_theme(template)
    ground, card, well = t["ground"], t["card"], t["well"]
    ink, muted, faint = t["ink"], t["muted"], t["faint"]
    head_font = _SERIF if t["heading_font"] == "serif" else _SANS
    head_size = 36 if t["heading_font"] == "serif" else 30
    holder_size = 26 if t["heading_font"] == "serif" else 22
    radius = t["card_radius"]
    logo_file = "logo-light-128.png" if t["dark"] else "logo-dark-128.png"
    site = _site_base()
    logo = (
        f'<img src="{escape(site, quote=True)}/landing/assets/img/{logo_file}" width="26" height="26" '
        f'alt="" style="display:inline-block;vertical-align:middle;border:0;margin-right:10px;" />'
        if site else ""
    )
    accent_bar = (
        f'<tr><td height="4" bgcolor="{t["accent"]}" style="height:4px;line-height:4px;font-size:0;background:{t["accent"]};'
        f'border-radius:{radius}px {radius}px 0 0;">&nbsp;</td></tr>'
        if t["accent"] else ""
    )
    holder = ""
    if holder_value:
        holder = f"""
              <tr><td class="px" style="padding:8px 40px 0;">
                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
                  <td bgcolor="{well}" style="background:{well};border-radius:12px;padding:18px 22px;">
                    <div style="font-family:{_MONO};font-size:11px;letter-spacing:0.12em;text-transform:uppercase;color:{faint};">{holder_label or ""}</div>
                    <div class="hv" style="overflow-wrap:anywhere;font-family:{head_font};font-size:{holder_size}px;line-height:1.25;color:{t["holder_ink"]};margin-top:6px;">{holder_value}</div>
                  </td>
                </tr></table>
              </td></tr>"""
    button = ""
    if button_url and button_text:
        br = t["button_radius"]
        button = f"""
              <tr><td align="left" style="padding:28px 40px 0;">
                <table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>
                  <td bgcolor="{t["button_bg"]}" style="background:{t["button_bg"]};border-radius:{br}px;">
                    <a href="{button_url}" style="display:inline-block;padding:14px 28px;font-family:{_SANS};font-size:15px;font-weight:600;color:{t["button_ink"]};text-decoration:none;border-radius:{br}px;">{button_text}&nbsp;&rarr;</a>
                  </td>
                </tr></table>
              </td></tr>"""
    note_rows = "".join(
        f'<tr><td class="px" style="padding:14px 40px 0;font-family:{_SANS};font-size:13px;line-height:1.65;color:{faint};">{n}</td></tr>'
        for n in (notes or [])
    )
    pixel = (
        f'<img src="{tracking_pixel_url}" width="1" height="1" alt="" style="display:block;border:0;width:1px;height:1px;" />'
        if tracking_pixel_url else ""
    )
    scheme = "dark light" if t["dark"] else "light dark"
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="color-scheme" content="{scheme}" />
    <meta name="supported-color-schemes" content="{scheme}" />
    <title>{heading}</title>
    <style>@media only screen and (max-width:480px){{.px{{padding-left:24px !important;padding-right:24px !important}}.hd{{font-size:28px !important}}.hv{{font-size:22px !important}}}}</style>
  </head>
  <body style="margin:0;padding:0;background:{ground};">
    <div style="display:none;max-height:0;overflow:hidden;opacity:0;color:{ground};">{preheader}</div>
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{ground}" style="background:{ground};">
      <tr><td align="center" style="padding:40px 16px;">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;">
          <tr><td style="padding:0 4px 20px;font-family:{_SANS};font-size:17px;font-weight:600;letter-spacing:-0.02em;color:{ink};">{logo}<span style="vertical-align:middle;">CertifyPro</span></td></tr>
          <tr><td bgcolor="{card}" style="background:{card};border-radius:{radius}px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{accent_bar}
              <tr><td class="px" style="padding:40px 40px 0;font-family:{_MONO};font-size:11px;letter-spacing:0.14em;text-transform:uppercase;color:{faint};">{label}</td></tr>
              <tr><td class="px hd" style="overflow-wrap:anywhere;padding:14px 40px 0;font-family:{head_font};font-size:{head_size}px;line-height:1.14;font-weight:{t["heading_weight"]};letter-spacing:-0.01em;color:{ink};">{heading}</td></tr>
              <tr><td class="px" style="padding:22px 40px 0;font-family:{_SANS};font-size:16px;line-height:1.5;color:{ink};">{greeting}</td></tr>
              <tr><td class="px" style="padding:10px 40px 20px;font-family:{_SANS};font-size:15px;line-height:1.7;color:{muted};">{body_html}</td></tr>{holder}{button}{note_rows}
              <tr><td style="padding:36px 0 0;"></td></tr>
            </table>
          </td></tr>
          <tr><td style="padding:22px 4px 0;font-family:{_MONO};font-size:11px;letter-spacing:0.1em;text-transform:uppercase;color:{faint};">Sent with CertifyPro &middot; Certificates anyone can verify</td></tr>
          <tr><td>{pixel}</td></tr>
        </table>
      </td></tr>
    </table>
  </body>
</html>
"""


def _build_html_body(
    display_name: str,
    subject: str,
    message_body: str,
    certificate_name: str,
    claim_url: str,
    tracking_pixel_url: str,
    email_template: Optional[str] = None,
) -> str:
    """HTML body of the certificate email."""
    return build_branded_email(
        heading=escape(subject),
        label="Certificate issued",
        greeting=f"Dear {escape(display_name)},",
        body_html=escape(message_body).replace("\n", "<br/>"),
        holder_label="Issued to",
        holder_value=escape(certificate_name),
        button_url=escape(claim_url, quote=True) if claim_url else None,
        button_text="View and share your certificate",
        notes=[
            "From that page you can add it to your LinkedIn profile, copy your verification link or download the PDF again.",
            "Your PDF is attached to this email for your records. Anyone can confirm it is genuine by scanning the QR code on it.",
        ] if claim_url else [
            "Your PDF is attached to this email for your records. Anyone can confirm it is genuine by scanning the QR code on it.",
        ],
        preheader=f"Your certificate, {escape(certificate_name)}, is attached.",
        tracking_pixel_url=escape(tracking_pixel_url, quote=True) if tracking_pixel_url else None,
        template=email_template,
    )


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
