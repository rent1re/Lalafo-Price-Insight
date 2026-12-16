"""Store listing photos in the database.

Render's free disk is wiped on every restart and deploy, so files would disappear.

Revision ID: 0003_photos
Revises: 0002_listing_photo_url
Create Date: 2026-12-17
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_photos"
down_revision = "0002_listing_photo_url"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "photos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("media_type", sa.String(16), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_photos_owner_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_photos"),
    )
    op.create_index("ix_photos_owner_id", "photos", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_photos_owner_id", table_name="photos")
    op.drop_table("photos")
