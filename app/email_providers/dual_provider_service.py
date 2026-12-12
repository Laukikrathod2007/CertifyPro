"""
Dual-provider email service with quota tracking and automatic failover.

Strategy:
1. Try primary provider (Brevo: 300/day)
2. If quota exhausted or fails, try secondary (Resend: 100/day)
3. Track daily quotas in database
4. Reset quotas at midnight UTC

This gives us 400 emails/day on free tier without hitting limits.
"""

import os
import logging
from datetime import datetime, timedelta
from typing import Optional, Tuple
from sqlalchemy.orm import Session

from . import EmailProvider, EmailMessage, SendResult
from .brevo_provider import BrevoProvider
from .resend_provider import ResendProvider

logger = logging.getLogger(__name__)


class DualProviderEmailService:
    """
    Manages multiple email providers with quota tracking and failover.
    
    Provider priority:
    1. Brevo (300/day free tier) - Primary
    2. Resend (100/day free tier) - Backup
    
    Quota tracking in database (EmailQuota table) with automatic midnight reset.
    """
    
    def __init__(self, db: Session):
        """
        Initialize dual-provider service.
        
        Args:
            db: SQLAlchemy session for quota tracking
        """
        self.db = db
        
        # Initialize providers (lazy, only if configured)
        self.providers: list[Tuple[EmailProvider, int]] = []
        
        # Try to initialize Brevo (primary)
        if os.getenv("BREVO_API_KEY"):
            try:
                brevo = BrevoProvider()
                self.providers.append((brevo, 300))  # (provider, daily_limit)
                logger.info("Brevo provider initialized (300/day)")
            except Exception as e:
                logger.warning(f"Brevo provider init failed: {e}")
        
        # Try to initialize Resend (backup)
        if os.getenv("RESEND_API_KEY"):
            try:
                resend = ResendProvider()
                self.providers.append((resend, 100))  # (provider, daily_limit)
                logger.info("Resend provider initialized (100/day)")
            except Exception as e:
                logger.warning(f"Resend provider init failed: {e}")
        
        if not self.providers:
            logger.warning(
                "No email providers configured. "
                "Set BREVO_API_KEY and/or RESEND_API_KEY in .env"
            )
    
    def send_email(self, message: EmailMessage) -> SendResult:
        """
        Send email with automatic provider selection and failover.
        
        Logic:
        1. Check each provider's remaining quota
        2. Try providers in priority order (Brevo -> Resend)
        3. Update quota count after successful send
        4. Return detailed SendResult with provider used
        
        Args:
            message: EmailMessage to send
            
        Returns:
            SendResult with success status and provider info
        """
        if not self.providers:
            return SendResult(
                success=False,
                error="No email providers configured",
                provider=None,
            )
        
        # Try each provider in order
        errors: list = []
        for provider, daily_limit in self.providers:
            provider_name = provider.get_provider_name().lower()
            
            # Check quota
            used_today = self._get_quota_used(provider_name)
            remaining = daily_limit - used_today
            
            if remaining <= 0:
                logger.info(
                    f"{provider.get_provider_name()} quota exhausted "
                    f"({used_today}/{daily_limit}), trying next provider"
                )
                errors.append(f"{provider.get_provider_name()}: daily quota used up")
                continue
            
            # Try to send
            logger.info(
                f"Attempting send via {provider.get_provider_name()} "
                f"({remaining} remaining today)"
            )
            
            result = provider.send_email(message)
            
            if result.success:
                # Update quota count
                self._increment_quota(provider_name)
                logger.info(
                    f"Email sent successfully via {provider.get_provider_name()} "
                    f"(message_id: {result.message_id})"
                )
                return result
            else:
                logger.warning(
                    f"{provider.get_provider_name()} send failed: {result.error}"
                )
                errors.append(result.error or f"{provider.get_provider_name()}: unknown error")
                # Continue to next provider
        
        # All providers failed
        return SendResult(
            success=False,
            error="All providers failed. " + " | ".join(errors),
            provider=None,
        )
    
    def _get_quota_used(self, provider_name: str) -> int:
        """
        Get number of emails sent today via this provider.
        
        Args:
            provider_name: 'brevo' or 'resend'
            
        Returns:
            Count of emails sent today
        """
        from app import models
        
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        
        quota = self.db.query(models.EmailQuota).filter(
            models.EmailQuota.provider == provider_name,
            models.EmailQuota.date == today_start.date(),
        ).first()
        
        return quota.count if quota else 0
    
    def _increment_quota(self, provider_name: str) -> None:
        """
        Increment today's quota count for this provider.
        
        Args:
            provider_name: 'brevo' or 'resend'
        """
        from app import models
        
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        
        quota = self.db.query(models.EmailQuota).filter(
            models.EmailQuota.provider == provider_name,
            models.EmailQuota.date == today_start.date(),
        ).first()
        
        if quota:
            quota.count += 1
        else:
            quota = models.EmailQuota(
                provider=provider_name,
                date=today_start.date(),
                count=1,
            )
            self.db.add(quota)
        
        self.db.commit()
    
    def get_quota_status(self) -> dict:
        """
        Get current quota status for all providers.
        
        Returns:
            Dict with provider quotas: {
                'brevo': {'used': 42, 'limit': 300, 'remaining': 258},
                'resend': {'used': 10, 'limit': 100, 'remaining': 90},
                'total': {'used': 52, 'limit': 400, 'remaining': 348}
            }
        """
        status = {}
        total_used = 0
        total_limit = 0
        
        for provider, daily_limit in self.providers:
            provider_name = provider.get_provider_name().lower()
            used = self._get_quota_used(provider_name)
            remaining = daily_limit - used
            
            status[provider_name] = {
                'used': used,
                'limit': daily_limit,
                'remaining': max(0, remaining),
            }
            
            total_used += used
            total_limit += daily_limit
        
        if status:
            status['total'] = {
                'used': total_used,
                'limit': total_limit,
                'remaining': max(0, total_limit - total_used),
            }
        
        return status
