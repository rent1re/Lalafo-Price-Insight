"""Avatar: the path of one of the user's own uploaded photos, empty for none.

Revision ID: 0005_user_avatar
Revises: 0004_user_profile
Create Date: 2026-12-17
"""

from alembic import op
import sqlalchemy as sa

revision = "0005_user_avatar"
down_revision = "0004_user_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("avatar_url", sa.String(80), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("avatar_url")
