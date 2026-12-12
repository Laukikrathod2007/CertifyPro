"""
Resend email provider.

Free tier: 100 emails/day, 3,000/month
API: https://resend.com/docs/api-reference/emails/send-email
Requires: RESEND_API_KEY environment variable
"""

import os
import logging
from typing import Optional
import requests

from . import EmailProvider, EmailMessage, SendResult, redact_secrets

logger = logging.getLogger(__name__)


class ResendProvider(EmailProvider):
    """
    Resend email provider implementation.
    
    Free tier limits:
    - 100 emails/day
    - 3,000 emails/month
    - Developer-friendly API
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Resend provider.
        
        Args:
            api_key: Resend API key (defaults to RESEND_API_KEY env var)
        """
        self.api_key = (api_key or os.getenv("RESEND_API_KEY") or "").strip()
        if not self.api_key:
            raise ValueError("RESEND_API_KEY not configured")
        
        self.base_url = "https://api.resend.com"
        self.daily_limit = 100
        
    def send_email(self, message: EmailMessage) -> SendResult:
        """
        Send email via Resend API.
        
        API Endpoint: POST /emails
        Docs: https://resend.com/docs/api-reference/emails/send-email
        """
        try:
            # Build Resend-specific payload
            from_header = message.from_email or os.getenv("SENDER_EMAIL")
            from_name = message.from_name or os.getenv("SENDER_NAME", "Certificate Team")
            
            payload = {
                "from": f"{from_name} <{from_header}>",
                "to": [message.to_email],
                "subject": message.subject,
                "html": message.html_body,
            }
            
            # Optional text fallback
            if message.text_body:
                payload["text"] = message.text_body
            
            # Optional reply-to
            if message.reply_to:
                payload["reply_to"] = message.reply_to
            
            # Attachments (if any)
            if message.attachments:
                payload["attachments"] = []
                for filename, content_bytes, mime_type in message.attachments:
                    import base64
                    payload["attachments"].append({
                        "filename": filename,
                        "content": base64.b64encode(content_bytes).decode("utf-8"),
                    })
            
            # Send request
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
            
            response = requests.post(
                f"{self.base_url}/emails",
                json=payload,
                headers=headers,
                timeout=30,
            )
            
            if response.status_code == 200:
                data = response.json()
                return SendResult(
                    success=True,
                    message_id=data.get("id"),
                    provider="resend",
                    quota_remaining=self.get_quota_remaining(),
                )
            else:
                error_msg = redact_secrets(f"Resend API error {response.status_code}: {response.text}")
                logger.error(error_msg)
                return SendResult(
                    success=False,
                    error=error_msg,
                    provider="resend",
                )
                
        except requests.exceptions.Timeout:
            error_msg = "Resend API timeout after 30 seconds"
            logger.error(error_msg)
            return SendResult(success=False, error=error_msg, provider="resend")
            
        except Exception as e:
            error_msg = redact_secrets(f"Resend send failed: {str(e)}")
            logger.exception(error_msg)
            return SendResult(success=False, error=error_msg, provider="resend")
    
    def get_quota_remaining(self) -> int:
        """
        Get remaining daily quota.
        
        Note: Resend doesn't provide real-time quota in API responses.
        We track locally in the database instead (see DualProviderEmailService).
        
        Returns:
            -1 (unknown, tracked externally)
        """
        # Resend doesn't expose quota in send response
        # We'll track this in our database instead
        return -1
    
    def get_provider_name(self) -> str:
        """Return provider name."""
        return "Resend"
