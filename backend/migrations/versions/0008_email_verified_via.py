"""How an address was confirmed: "email" (the link) or "migration" (marked by 0006).

Lets old accounts, confirmed automatically, be asked to confirm by email
(backend/scripts/request_verification.py). Nothing is deleted or reset here.

- A used confirmation link exists -> "email".
- Otherwise confirmed (that can only be 0006, which copied created_at) -> "migration".
- Not confirmed -> NULL.

Revision ID: 0008_email_verified_via
Revises: 0007_photo_vectors
Create Date: 2026-12-18
"""

from alembic import op
import sqlalchemy as sa

revision = "0008_email_verified_via"
down_revision = "0007_photo_vectors"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("email_verified_via", sa.String(16), nullable=True))
    op.execute(
        "UPDATE users SET email_verified_via = 'email' WHERE EXISTS ("
        "SELECT 1 FROM email_verifications v "
        "WHERE v.user_id = users.id AND v.used_at IS NOT NULL)"
    )
    op.execute(
        "UPDATE users SET email_verified_via = 'migration' "
        "WHERE email_verified_at IS NOT NULL AND email_verified_via IS NULL"
    )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("email_verified_via")
