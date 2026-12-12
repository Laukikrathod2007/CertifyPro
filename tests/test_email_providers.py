"""
Tests for dual-provider email system with quota tracking.

Tests cover:
- Brevo provider send/fail
- Resend provider send/fail
- DualProviderEmailService quota tracking
- Automatic failover when primary exhausted
- Database quota persistence
"""

import os
from contextlib import contextmanager

import pytest
from datetime import datetime, date
from unittest.mock import Mock, patch
from sqlalchemy.orm import Session

from app.email_providers import EmailMessage, SendResult
from app.email_providers.brevo_provider import BrevoProvider
from app.email_providers.resend_provider import ResendProvider
from app.email_providers.dual_provider_service import DualProviderEmailService
from app import models

_PROVIDER_KEYS = ("BREVO_API_KEY", "RESEND_API_KEY")


@contextmanager
def provider_env(values):
    """Set only the email provider keys for a test.

    patch.dict(os.environ, ..., clear=True) removes SYSTEMROOT and PATH on
    Windows, which makes socket and SSL initialisation hang.
    """
    with patch.dict("os.environ", values):
        for key in _PROVIDER_KEYS:
            if key not in values:
                os.environ.pop(key, None)
        yield


@pytest.fixture
def test_message() -> EmailMessage:
    """Create a test email message."""
    return EmailMessage(
        to_email="recipient@example.com",
        to_name="Test Recipient",
        subject="Test Certificate",
        html_body="<h1>Your Certificate</h1><p>Congratulations!</p>",
        text_body="Your Certificate\n\nCongratulations!",
        from_email="sender@example.com",
        from_name="Certificate Team",
    )


class TestBrevoProvider:
    """Test Brevo email provider."""
    
    def test_init_with_api_key(self):
        """Should initialize with explicit API key."""
        provider = BrevoProvider(api_key="test-brevo-key")
        assert provider.api_key == "test-brevo-key"
        assert provider.daily_limit == 300
    
    def test_init_missing_key_raises(self):
        """Should raise if API key not provided."""
        with provider_env({}):
            with pytest.raises(ValueError, match="BREVO_API_KEY not configured"):
                BrevoProvider()
    
    @patch('app.email_providers.brevo_provider.requests.post')
    def test_send_success(self, mock_post, test_message):
        """Should send email successfully via Brevo API."""
        # Mock successful API response
        mock_response = Mock()
        mock_response.status_code = 201
        mock_response.json.return_value = {"messageId": "brevo-msg-123"}
        mock_post.return_value = mock_response
        
        provider = BrevoProvider(api_key="test-key")
        result = provider.send_email(test_message)
        
        assert result.success is True
        assert result.message_id == "brevo-msg-123"
        assert result.provider == "brevo"
        
        # Verify API call
        mock_post.assert_called_once()
        call_args = mock_post.call_args
        assert call_args[0][0] == "https://api.brevo.com/v3/smtp/email"
        assert call_args[1]["headers"]["api-key"] == "test-key"
    
    @patch('app.email_providers.brevo_provider.requests.post')
    def test_send_failure(self, mock_post, test_message):
        """Should handle API error gracefully."""
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.text = "Invalid sender email"
        mock_post.return_value = mock_response
        
        provider = BrevoProvider(api_key="test-key")
        result = provider.send_email(test_message)
        
        assert result.success is False
        assert "400" in result.error
        assert result.provider == "brevo"
    
    @patch('app.email_providers.brevo_provider.requests.post')
    def test_send_timeout(self, mock_post, test_message):
        """Should handle timeout gracefully."""
        import requests
        mock_post.side_effect = requests.exceptions.Timeout()
        
        provider = BrevoProvider(api_key="test-key")
        result = provider.send_email(test_message)
        
        assert result.success is False
        assert "timeout" in result.error.lower()
        assert result.provider == "brevo"
    
    def test_get_provider_name(self):
        """Should return 'Brevo'."""
        provider = BrevoProvider(api_key="test-key")
        assert provider.get_provider_name() == "Brevo"


class TestResendProvider:
    """Test Resend email provider."""
    
    def test_init_with_api_key(self):
        """Should initialize with explicit API key."""
        provider = ResendProvider(api_key="test-resend-key")
        assert provider.api_key == "test-resend-key"
        assert provider.daily_limit == 100
    
    def test_init_missing_key_raises(self):
        """Should raise if API key not provided."""
        with provider_env({}):
            with pytest.raises(ValueError, match="RESEND_API_KEY not configured"):
                ResendProvider()
    
    @patch('app.email_providers.resend_provider.requests.post')
    def test_send_success(self, mock_post, test_message):
        """Should send email successfully via Resend API."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "resend-msg-456"}
        mock_post.return_value = mock_response
        
        provider = ResendProvider(api_key="test-key")
        result = provider.send_email(test_message)
        
        assert result.success is True
        assert result.message_id == "resend-msg-456"
        assert result.provider == "resend"
        
        # Verify API call
        mock_post.assert_called_once()
        call_args = mock_post.call_args
        assert call_args[0][0] == "https://api.resend.com/emails"
        assert call_args[1]["headers"]["Authorization"] == "Bearer test-key"
    
    @patch('app.email_providers.resend_provider.requests.post')
    def test_send_failure(self, mock_post, test_message):
        """Should handle API error gracefully."""
        mock_response = Mock()
        mock_response.status_code = 422
        mock_response.text = "Validation error"
        mock_post.return_value = mock_response
        
        provider = ResendProvider(api_key="test-key")
        result = provider.send_email(test_message)
        
        assert result.success is False
        assert "422" in result.error
        assert result.provider == "resend"
    
    def test_get_provider_name(self):
        """Should return 'Resend'."""
        provider = ResendProvider(api_key="test-key")
        assert provider.get_provider_name() == "Resend"


class TestDualProviderEmailService:
    """Test dual-provider email service with quota tracking."""
    
    @pytest.fixture
    def mock_db(self):
        """Create a mock database session."""
        db = Mock(spec=Session)
        db.query.return_value.filter.return_value.first.return_value = None
        return db
    
    def test_init_no_providers_configured(self, mock_db):
        """Should warn when no providers are configured."""
        with provider_env({}):
            service = DualProviderEmailService(mock_db)
            assert len(service.providers) == 0
    
    def test_init_with_brevo_only(self, mock_db):
        """Should initialize with Brevo when API key provided."""
        with provider_env({'BREVO_API_KEY': 'test-brevo-key'}):
            service = DualProviderEmailService(mock_db)
            assert len(service.providers) == 1
            assert service.providers[0][0].get_provider_name() == "Brevo"
            assert service.providers[0][1] == 300  # daily limit
    
    def test_init_with_both_providers(self, mock_db):
        """Should initialize with both providers."""
        with provider_env({
            'BREVO_API_KEY': 'test-brevo-key',
            'RESEND_API_KEY': 'test-resend-key',
        }):
            service = DualProviderEmailService(mock_db)
            assert len(service.providers) == 2
            assert service.providers[0][0].get_provider_name() == "Brevo"
            assert service.providers[1][0].get_provider_name() == "Resend"
    
    def test_send_no_providers_fails(self, mock_db, test_message):
        """Should fail gracefully when no providers configured."""
        with provider_env({}):
            service = DualProviderEmailService(mock_db)
            result = service.send_email(test_message)
            
            assert result.success is False
            assert "No email providers configured" in result.error
    
    def test_send_primary_success(self, mock_db, test_message):
        """Should send via primary provider (Brevo) when quota available."""
        with provider_env({'BREVO_API_KEY': 'test-key'}):
            service = DualProviderEmailService(mock_db)
            
            # Mock successful send
            with patch.object(service.providers[0][0], 'send_email') as mock_send:
                mock_send.return_value = SendResult(
                    success=True,
                    message_id="brevo-123",
                    provider="brevo",
                )
                
                result = service.send_email(test_message)
                
                assert result.success is True
                assert result.message_id == "brevo-123"
                assert result.provider == "brevo"
                mock_send.assert_called_once_with(test_message)
    
    def test_send_primary_exhausted_fails_to_secondary(self, mock_db, test_message):
        """Should failover to secondary when primary quota exhausted."""
        with provider_env({
            'BREVO_API_KEY': 'test-brevo',
            'RESEND_API_KEY': 'test-resend',
        }):
            service = DualProviderEmailService(mock_db)
            
            # Mock Brevo exhausted (300/300 used)
            brevo_quota = models.EmailQuota(
                provider="brevo",
                date=date.today(),
                count=300,
            )
            mock_db.query.return_value.filter.return_value.first.side_effect = [
                brevo_quota,  # First call: check Brevo quota
                None,  # Second call: check Resend quota (0 used)
                None,  # Third call: increment Resend quota
            ]
            
            # Mock Resend successful send
            with patch.object(service.providers[1][0], 'send_email') as mock_send:
                mock_send.return_value = SendResult(
                    success=True,
                    message_id="resend-456",
                    provider="resend",
                )
                
                result = service.send_email(test_message)
                
                assert result.success is True
                assert result.message_id == "resend-456"
                assert result.provider == "resend"
    
    def test_send_all_exhausted_fails(self, mock_db, test_message):
        """Should fail when all providers exhausted."""
        with provider_env({
            'BREVO_API_KEY': 'test-brevo',
            'RESEND_API_KEY': 'test-resend',
        }):
            service = DualProviderEmailService(mock_db)
            
            # Mock both providers exhausted
            brevo_quota = models.EmailQuota(provider="brevo", date=date.today(), count=300)
            resend_quota = models.EmailQuota(provider="resend", date=date.today(), count=100)
            
            mock_db.query.return_value.filter.return_value.first.side_effect = [
                brevo_quota,
                resend_quota,
            ]
            
            result = service.send_email(test_message)
            
            assert result.success is False
            assert "All providers failed" in result.error
    
    def test_get_quota_status(self, mock_db):
        """Should return quota status for all providers."""
        with provider_env({
            'BREVO_API_KEY': 'test-brevo',
            'RESEND_API_KEY': 'test-resend',
        }):
            service = DualProviderEmailService(mock_db)
            
            # Mock quota records
            brevo_quota = models.EmailQuota(provider="brevo", date=date.today(), count=42)
            resend_quota = models.EmailQuota(provider="resend", date=date.today(), count=10)
            
            mock_db.query.return_value.filter.return_value.first.side_effect = [
                brevo_quota,
                resend_quota,
            ]
            
            status = service.get_quota_status()
            
            assert status['brevo'] == {'used': 42, 'limit': 300, 'remaining': 258}
            assert status['resend'] == {'used': 10, 'limit': 100, 'remaining': 90}
            assert status['total'] == {'used': 52, 'limit': 400, 'remaining': 348}
    
    def test_quota_persistence(self, mock_db, test_message):
        """Should persist quota count to database after successful send."""
        with provider_env({'BREVO_API_KEY': 'test-key'}):
            service = DualProviderEmailService(mock_db)
            
            # Mock successful send
            with patch.object(service.providers[0][0], 'send_email') as mock_send:
                mock_send.return_value = SendResult(success=True, provider="brevo")
                
                service.send_email(test_message)
                
                # Verify database operations
                assert mock_db.add.called
                assert mock_db.commit.called


def test_when_every_provider_fails_the_message_names_each_one(test_message):
    """Showing only the last provider's error hid why the first one (Brevo) failed."""
    db = Mock(spec=Session)
    db.query.return_value.filter.return_value.first.return_value = None
    with provider_env({"BREVO_API_KEY": "test-brevo", "RESEND_API_KEY": "test-resend"}):
        service = DualProviderEmailService(db)
        with patch.object(service.providers[0][0], "send_email") as brevo, \
                patch.object(service.providers[1][0], "send_email") as resend:
            brevo.return_value = SendResult(success=False, error="Brevo API error 401: unrecognised IP", provider="brevo")
            resend.return_value = SendResult(success=False, error="Resend API error 403: domain not verified", provider="resend")
            result = service.send_email(test_message)
    assert result.success is False
    assert "All providers failed" in result.error
    assert "Brevo API error 401: unrecognised IP" in result.error
    assert "Resend API error 403: domain not verified" in result.error
