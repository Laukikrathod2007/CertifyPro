from datetime import datetime

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import relationship

from .database import Base


class User(Base):
    """Admin user who can issue and manage certificates."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    organization = relationship("Organization", back_populates="owner", uselist=False)


class BootstrapClaim(Base):
    """Database-enforced one-time claim for initial administrator setup."""
    __tablename__ = "bootstrap_claims"

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Organization(Base):
    """Multi-tenant organization boundary."""
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, index=True, nullable=False)
    logo_url = Column(String(500), nullable=True)
    website = Column(String(500), nullable=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Multi-tenant layout and template storage
    custom_layout = Column(Text, nullable=True)
    custom_template_filename = Column(String(255), nullable=True)
    template_storage_key = Column(String(500), nullable=True)  # S3/R2 key for uploaded template
    email_template = Column(String(32), nullable=True)  # design id from app/email_templates.py; NULL = default

    owner = relationship("User", back_populates="organization")
    participants = relationship("Participant", back_populates="organization", cascade="all, delete-orphan")


class Participant(Base):
    """Recipient of a certificate with verifiable metadata and event labels."""
    __tablename__ = "participants"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    display_name = Column(String(255), nullable=True)
    email = Column(String(255), index=True, nullable=True)
    backup_email = Column(String(255), index=True, nullable=True)
    delivery_mode = Column(String(50), nullable=False, default="email")  # 'email', 'offline', 'dispatched_to_backup'
    document_type = Column(String(50), nullable=False, default="certificate")  # 'certificate', 'badge', 'letter', 'ticket'
    status = Column(String(50), nullable=False, default="pending")
    error_message = Column(Text, nullable=True)
    certificate_file = Column(String(500), nullable=True)
    storage_key = Column(String(500), nullable=True)  # S3/R2 object key
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_sent_at = Column(DateTime, nullable=True)
    attempts = Column(Integer, nullable=False, default=0)

    # Organization multi-tenancy
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    organization = relationship("Organization", back_populates="participants")

    # Verification token (UUID v4)
    verify_token = Column(String(36), unique=True, nullable=True, index=True)

    # Revocation & Expiry
    is_revoked = Column(Boolean, nullable=False, default=False)
    expires_at = Column(DateTime, nullable=True)

    # Event label / Course title (Sertifier model)
    event_name = Column(String(255), nullable=True)

    # Engagement tracking
    claimed_at = Column(DateTime, nullable=True)
    email_opened_at = Column(DateTime, nullable=True)

    # Extra dynamic attributes (skills, credential id, grade) stored as JSON
    attributes_json = Column(Text, nullable=True)

    attempts_log = relationship("SendAttempt", back_populates="participant", cascade="all, delete-orphan")


class SendAttempt(Base):
    __tablename__ = "send_attempts"

    id = Column(Integer, primary_key=True, index=True)
    participant_id = Column(Integer, ForeignKey("participants.id"), nullable=False, index=True)
    status = Column(String(50), nullable=False)
    error_message = Column(Text, nullable=True)
    provider = Column(String(50), nullable=True)  # 'brevo', 'resend', or legacy provider
    attempted_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    participant = relationship("Participant", back_populates="attempts_log")


class EmailJob(Base):
    """Durable dispatch state so queued work survives an application restart."""
    __tablename__ = "email_jobs"
    __table_args__ = (
        Index(
            "uq_email_jobs_active_owner",
            "owner_id",
            unique=True,
            sqlite_where=text("status IN ('queued', 'running')"),
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    id = Column(String(36), primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    subject = Column(String(998), nullable=True)
    message_body = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="queued", index=True)
    total = Column(Integer, nullable=False, default=0)
    sent = Column(Integer, nullable=False, default=0)
    failed = Column(Integer, nullable=False, default=0)
    skipped = Column(Integer, nullable=False, default=0)
    target_participant_ids = Column(Text, nullable=True)
    worker_id = Column(String(36), nullable=True)
    lease_expires_at = Column(DateTime, nullable=True, index=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class EmailQuota(Base):
    """Daily email quota tracking per provider for intelligent load distribution."""
    __tablename__ = "email_quota"

    id = Column(Integer, primary_key=True, index=True)
    provider = Column(String(50), nullable=False)  # 'brevo', 'resend'
    date = Column(Date, nullable=False)  # Date of quota (resets daily)
    count = Column(Integer, nullable=False, default=0)  # Number of emails sent
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("ix_email_quota_provider_date", "provider", "date", unique=True),
    )


class IntegrationKey(Base):
    """Revocable organization-scoped credential for external automation."""
    __tablename__ = "integration_keys"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    name = Column(String(100), nullable=False)
    key_prefix = Column(String(24), nullable=False)
    key_hash = Column(String(64), unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_used_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    rate_window_started_at = Column(DateTime, nullable=True)
    rate_window_count = Column(Integer, nullable=False, default=0)


class IntegrationEvent(Base):
    """Idempotency receipt linking one external event to one participant/job."""
    __tablename__ = "integration_events"
    __table_args__ = (
        UniqueConstraint("integration_key_id", "source_event_id", name="uq_integration_event_source"),
    )

    id = Column(Integer, primary_key=True, index=True)
    integration_key_id = Column(Integer, ForeignKey("integration_keys.id"), nullable=False, index=True)
    source_event_id = Column(String(200), nullable=False)
    participant_id = Column(Integer, ForeignKey("participants.id"), nullable=False)
    job_id = Column(String(36), ForeignKey("email_jobs.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class AccessRequest(Base):
    """A visitor's request for an account. The owner reviews it, then approves (sends a
    personal single-use invite) or declines. Only a hash of the invite token is stored."""
    __tablename__ = "access_requests"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    email = Column(String(320), nullable=False, index=True)
    organization = Column(String(200), nullable=False)
    role = Column(String(100), nullable=True)
    use_case = Column(String(40), nullable=True)      # "events" or "training"
    volume = Column(String(40), nullable=True)        # rough certificates per year
    message = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="pending", index=True)  # pending, approved, declined, registered
    invite_hash = Column(String(64), unique=True, nullable=True)
    invite_expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    decided_at = Column(DateTime, nullable=True)
    decided_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    registered_at = Column(DateTime, nullable=True)
