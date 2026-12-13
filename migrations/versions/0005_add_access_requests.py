"""Add access requests

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-13

Visitors ask for an account from the landing page. The owner approves with a
personal single-use invite or declines. Only a hash of the invite token is kept.
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "access_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("organization", sa.String(200), nullable=False),
        sa.Column("role", sa.String(100), nullable=True),
        sa.Column("use_case", sa.String(40), nullable=True),
        sa.Column("volume", sa.String(40), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("invite_hash", sa.String(64), nullable=True, unique=True),
        sa.Column("invite_expires_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("decided_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("registered_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_access_requests_id", "access_requests", ["id"])
    op.create_index("ix_access_requests_email", "access_requests", ["email"])
    op.create_index("ix_access_requests_status", "access_requests", ["status"])


def downgrade():
    op.drop_index("ix_access_requests_status", "access_requests")
    op.drop_index("ix_access_requests_email", "access_requests")
    op.drop_index("ix_access_requests_id", "access_requests")
    op.drop_table("access_requests")
