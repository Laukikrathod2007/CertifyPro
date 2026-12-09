"""add_email_quota_tracking

Revision ID: 825a892bd995
Revises: 0003
Create Date: 2026-12-09 18:37:30.129123+00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '825a892bd995'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create email_quota table for tracking daily provider quotas
    op.create_table(
        'email_quota',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('provider', sa.String(length=50), nullable=False),
        sa.Column('date', sa.Date(), nullable=False),
        sa.Column('count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.PrimaryKeyConstraint('id'),
    )
    
    # Create unique index on provider + date for efficient lookups
    op.create_index(
        'ix_email_quota_provider_date',
        'email_quota',
        ['provider', 'date'],
        unique=True
    )
    
    # Add provider column to send_attempts for tracking which provider was used
    op.add_column('send_attempts', sa.Column('provider', sa.String(length=50), nullable=True))
    
    # Add index for provider tracking
    op.create_index('ix_send_attempts_provider', 'send_attempts', ['provider'])


def downgrade() -> None:
    # Remove provider index and column from send_attempts
    op.drop_index('ix_send_attempts_provider', table_name='send_attempts')
    op.drop_column('send_attempts', 'provider')
    
    # Drop email_quota table and index
    op.drop_index('ix_email_quota_provider_date', table_name='email_quota')
    op.drop_table('email_quota')
