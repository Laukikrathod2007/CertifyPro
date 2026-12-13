"""Add the organization's chosen certificate email design

Revision ID: 0004
Revises: 825a892bd995
Create Date: 2026-12-12

An organization picks one of the email designs in app/email_templates.py. NULL
means the default design, so existing organizations are unchanged.
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0004"
down_revision = "825a892bd995"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("organizations", sa.Column("email_template", sa.String(32), nullable=True))


def downgrade():
    op.drop_column("organizations", "email_template")
