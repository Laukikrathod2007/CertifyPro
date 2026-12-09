"""Add backup email, delivery mode, document type, and attributes_json.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-15 02:20:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "participants" in existing_tables:
        existing_cols = {col["name"] for col in inspector.get_columns("participants")}

        if "attributes_json" not in existing_cols:
            op.add_column("participants", sa.Column("attributes_json", sa.Text(), nullable=True))

        if "backup_email" not in existing_cols:
            op.add_column("participants", sa.Column("backup_email", sa.String(255), nullable=True))
            try:
                op.create_index("ix_participants_backup_email", "participants", ["backup_email"])
            except Exception:
                pass

        if "delivery_mode" not in existing_cols:
            op.add_column(
                "participants",
                sa.Column("delivery_mode", sa.String(50), nullable=False, server_default="email"),
            )

        if "document_type" not in existing_cols:
            op.add_column(
                "participants",
                sa.Column("document_type", sa.String(50), nullable=False, server_default="certificate"),
            )


def downgrade() -> None:
    pass
