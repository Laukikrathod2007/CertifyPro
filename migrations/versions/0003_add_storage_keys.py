"""Add storage keys for cloud storage support

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09

Adds storage_key column to participants table to support cloud storage (R2, S3)
instead of relying on local filesystem paths.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    # Add storage_key column to participants
    # This stores the cloud storage key (e.g., "certificates/org_123/cert_abc123.pdf")
    # Nullable for backward compatibility with existing certificates using certificate_file
    op.add_column('participants', sa.Column('storage_key', sa.String(500), nullable=True))
    
    # Add index for faster lookups
    op.create_index('ix_participants_storage_key', 'participants', ['storage_key'])
    
    # Add storage_key column to organizations for custom templates
    op.add_column('organizations', sa.Column('template_storage_key', sa.String(500), nullable=True))


def downgrade():
    op.drop_index('ix_participants_storage_key', 'participants')
    op.drop_column('participants', 'storage_key')
    op.drop_column('organizations', 'template_storage_key')
