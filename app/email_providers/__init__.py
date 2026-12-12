"""
Email provider abstraction for multi-provider email delivery.

Supports Brevo (formerly Sendinblue) and Resend with automatic quota tracking
and failover. This enables free-tier operation with 300/day (Brevo) + 100/day 
(Resend) = 400 emails/day without hitting limits.
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class EmailMessage:
    """Structured email message for provider-agnostic sending."""
    
    to_email: str
    to_name: str
    subject: str
    html_body: str
    text_body: Optional[str] = None
    from_email: Optional[str] = None
    from_name: Optional[str] = None
    reply_to: Optional[str] = None
    attachments: Optional[list] = None  # [(filename, content_bytes, mime_type), ...]


@dataclass
class SendResult:
    """Result of an email send attempt."""
    
    success: bool
    message_id: Optional[str] = None
    error: Optional[str] = None
    provider: Optional[str] = None
    quota_remaining: Optional[int] = None


class EmailProvider(ABC):
    """
    Abstract base class for email service providers.
    
    All providers must implement send_email() and get_quota_remaining().
    Quota tracking enables intelligent provider selection and failover.
    """
    
    @abstractmethod
    def send_email(self, message: EmailMessage) -> SendResult:
        """
        Send an email through this provider.
        
        Args:
            message: EmailMessage with all required fields
            
        Returns:
            SendResult with success status, message_id, and quota info
            
        Raises:
            Exception with descriptive error if provider is unavailable
        """
        pass
    
    @abstractmethod
    def get_quota_remaining(self) -> int:
        """
        Get remaining daily quota for this provider.
        
        Returns:
            Number of emails remaining in today's quota, or -1 if unknown
        """
        pass
    
    @abstractmethod
    def get_provider_name(self) -> str:
        """Return human-readable provider name (e.g., 'Brevo', 'Resend')."""
        pass


_SECRET_PATTERNS = (
    re.compile(r"xkeysib-[A-Za-z0-9_\-]+"),   # Brevo API key
    re.compile(r"\bre_[A-Za-z0-9_]{12,}"),    # Resend API key
)


def redact_secrets(text: str) -> str:
    """Replace API keys in text with [redacted].

    Library errors can echo the request headers, which hold the key, and the
    message is shown to organizers and stored with the failed recipient.
    """
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[redacted]", text)
    return text
