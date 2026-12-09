"""Initial compatibility baseline.

This migration stamps the database as being at the application's initial
schema revision.  Running ``alembic upgrade head`` on a fresh database
creates all tables; running it against an existing database (created by
the old ``Base.metadata.create_all`` path) is a no-op because the tables
already exist.

Revision ID: 0001
Revises:
Create Date: 2026-10-06 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create all tables if they do not already exist."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "users" not in existing_tables:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("email", sa.String(255), unique=True, nullable=False, index=True),
            sa.Column("hashed_password", sa.String(255), nullable=False),
            sa.Column("full_name", sa.String(255), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )

    if "bootstrap_claims" not in existing_tables:
        op.create_table(
            "bootstrap_claims",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )

    if "organizations" not in existing_tables:
        op.create_table(
            "organizations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("slug", sa.String(100), unique=True, nullable=False, index=True),
            sa.Column("logo_url", sa.String(500), nullable=True),
            sa.Column("website", sa.String(500), nullable=True),
            sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, unique=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("custom_layout", sa.Text(), nullable=True),
            sa.Column("custom_template_filename", sa.String(255), nullable=True),
        )

    if "participants" not in existing_tables:
        op.create_table(
            "participants",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("display_name", sa.String(255), nullable=True),
            sa.Column("email", sa.String(255), nullable=False, index=True),
            sa.Column("status", sa.String(50), nullable=False, server_default="pending"),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("certificate_file", sa.String(500), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("last_sent_at", sa.DateTime(), nullable=True),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=True, index=True),
            sa.Column("verify_token", sa.String(36), unique=True, nullable=True, index=True),
            sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.Column("event_name", sa.String(255), nullable=True),
            sa.Column("claimed_at", sa.DateTime(), nullable=True),
            sa.Column("email_opened_at", sa.DateTime(), nullable=True),
            sa.Column("attributes_json", sa.Text(), nullable=True),
        )

    if "send_attempts" not in existing_tables:
        op.create_table(
            "send_attempts",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("participant_id", sa.Integer(), sa.ForeignKey("participants.id"), nullable=False, index=True),
            sa.Column("status", sa.String(50), nullable=False),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("attempted_at", sa.DateTime(), nullable=False),
        )

    if "email_jobs" not in existing_tables:
        op.create_table(
            "email_jobs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=True, index=True),
            sa.Column("subject", sa.String(998), nullable=True),
            sa.Column("message_body", sa.Text(), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="queued", index=True),
            sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sent", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("skipped", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("target_participant_ids", sa.Text(), nullable=True),
            sa.Column("worker_id", sa.String(36), nullable=True),
            sa.Column("lease_expires_at", sa.DateTime(), nullable=True, index=True),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if "integration_keys" not in existing_tables:
        op.create_table(
            "integration_keys",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=True, index=True),
            sa.Column("name", sa.String(100), nullable=False),
            sa.Column("key_prefix", sa.String(24), nullable=False),
            sa.Column("key_hash", sa.String(64), unique=True, nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("last_used_at", sa.DateTime(), nullable=True),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.Column("rate_window_started_at", sa.DateTime(), nullable=True),
            sa.Column("rate_window_count", sa.Integer(), nullable=False, server_default="0"),
        )

    if "integration_events" not in existing_tables:
        op.create_table(
            "integration_events",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("integration_key_id", sa.Integer(), sa.ForeignKey("integration_keys.id"), nullable=False, index=True),
            sa.Column("source_event_id", sa.String(200), nullable=False),
            sa.Column("participant_id", sa.Integer(), sa.ForeignKey("participants.id"), nullable=False),
            sa.Column("job_id", sa.String(36), sa.ForeignKey("email_jobs.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("integration_key_id", "source_event_id", name="uq_integration_event_source"),
        )


def downgrade() -> None:
    """Drop all application tables in reverse dependency order."""
    op.drop_table("integration_events")
    op.drop_table("integration_keys")
    op.drop_table("email_jobs")
    op.drop_table("send_attempts")
    op.drop_table("participants")
    op.drop_table("organizations")
    op.drop_table("bootstrap_claims")
    op.drop_table("users")
