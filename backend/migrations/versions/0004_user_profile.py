"""Public seller profile: display name, city and about.

Existing users get the neutral name «Продавец», never a part of their email.

Revision ID: 0004_user_profile
Revises: 0003_photos
Create Date: 2026-12-17
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_user_profile"
down_revision = "0003_photos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(
            sa.Column("display_name", sa.String(50), nullable=False, server_default="Продавец")
        )
        batch.add_column(sa.Column("city", sa.String(50), nullable=False, server_default=""))
        batch.add_column(sa.Column("about", sa.String(300), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("about")
        batch.drop_column("city")
        batch.drop_column("display_name")
