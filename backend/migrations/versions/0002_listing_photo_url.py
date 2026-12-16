"""Add photo_url column to listings table.

Revision ID: 0002_listing_photo_url
Revises: 0001_unified_schema
Create Date: 2026-12-17
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_listing_photo_url"
down_revision = "0001_unified_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "listings",
        sa.Column("photo_url", sa.String(512), server_default="", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("listings", "photo_url")
