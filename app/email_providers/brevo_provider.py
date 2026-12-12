"""
Brevo (formerly Sendinblue) email provider.

Free tier: 300 emails/day
API: https://developers.brevo.com/docs
Requires: BREVO_API_KEY environment variable
"""

import os
import logging
from typing import Optional
import requests

from . import EmailProvider, EmailMessage, SendResult, redact_secrets

logger = logging.getLogger(__name__)


class BrevoProvider(EmailProvider):
    """
    Brevo email provider implementation.
    
    Free tier limits:
    - 300 emails/day
    - Unlimited contacts
    - Transactional email API
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Brevo provider.
        
        Args:
            api_key: Brevo API key (defaults to BREVO_API_KEY env var)
        """
        self.api_key = (api_key or os.getenv("BREVO_API_KEY") or "").strip()
        if not self.api_key:
            raise ValueError("BREVO_API_KEY not configured")
        
        self.base_url = "https://api.brevo.com/v3"
        self.daily_limit = 300
        
    def send_email(self, message: EmailMessage) -> SendResult:
        """
        Send email via Brevo API.
        
        API Endpoint: POST /smtp/email
        Docs: https://developers.brevo.com/reference/sendtransacemail
        """
        try:
            # Build Brevo-specific payload
            payload = {
                "sender": {
                    "email": message.from_email or os.getenv("SENDER_EMAIL"),
                    "name": message.from_name or os.getenv("SENDER_NAME", "Certificate Team"),
                },
                "to": [
                    {
                        "email": message.to_email,
                        "name": message.to_name,
                    }
                ],
                "subject": message.subject,
                "htmlContent": message.html_body,
            }
            
            # Optional text fallback
            if message.text_body:
                payload["textContent"] = message.text_body
            
            # Optional reply-to
            if message.reply_to:
                payload["replyTo"] = {"email": message.reply_to}
            
            # Attachments (if any)
            if message.attachments:
                payload["attachment"] = []
                for filename, content_bytes, mime_type in message.attachments:
                    import base64
                    payload["attachment"].append({
                        "name": filename,
                        "content": base64.b64encode(content_bytes).decode("utf-8"),
                    })
            
            # Send request
            headers = {
                "api-key": self.api_key,
                "Content-Type": "application/json",
                "accept": "application/json",
            }
            
            response = requests.post(
                f"{self.base_url}/smtp/email",
                json=payload,
                headers=headers,
                timeout=30,
            )
            
            if response.status_code == 201:
                data = response.json()
                return SendResult(
                    success=True,
                    message_id=data.get("messageId"),
                    provider="brevo",
                    quota_remaining=self.get_quota_remaining(),
                )
            else:
                error_msg = redact_secrets(f"Brevo API error {response.status_code}: {response.text}")
                logger.error(error_msg)
                return SendResult(
                    success=False,
                    error=error_msg,
                    provider="brevo",
                )
                
        except requests.exceptions.Timeout:
            error_msg = "Brevo API timeout after 30 seconds"
            logger.error(error_msg)
            return SendResult(success=False, error=error_msg, provider="brevo")
            
        except Exception as e:
            error_msg = redact_secrets(f"Brevo send failed: {str(e)}")
            logger.exception(error_msg)
            return SendResult(success=False, error=error_msg, provider="brevo")
    
    def get_quota_remaining(self) -> int:
        """
        Get remaining daily quota from Brevo account info.
        
        Note: Brevo doesn't provide real-time quota in API responses.
        We track locally in the database instead (see DualProviderEmailService).
        
        Returns:
            -1 (unknown, tracked externally)
        """
        # Brevo doesn't expose quota in send response or a dedicated endpoint
        # We'll track this in our database instead
        return -1
    
    def get_provider_name(self) -> str:
        """Return provider name."""
        return "Brevo"
