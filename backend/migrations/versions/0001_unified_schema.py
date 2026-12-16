"""Unified schema: users and one listings table for user listings and market data.

Revision ID: 0001_unified_schema
Revises:
Create Date: 2026-12-17

Before Alembic, the first deploy created `listings` (and possibly `users`) with
SQLAlchemy create_all. Such pre-Alembic tables only hold demo posts, so they are
dropped and recreated here instead of being migrated column by column.
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_unified_schema"
down_revision = None
branch_labels = None
depends_on = None


def _drop_pre_alembic_tables() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "listings" in tables:
        columns = {c["name"] for c in inspector.get_columns("listings")}
        if "source" not in columns:
            op.drop_table("listings")
            if "users" in tables:
                op.drop_table("users")


def upgrade() -> None:
    _drop_pre_alembic_tables()
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_table(
        "listings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("brand", sa.String(80), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("storage_gb", sa.String(8), nullable=False),
        sa.Column("condition", sa.String(16), nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("description", sa.String(4000), nullable=False),
        sa.Column("price", sa.BigInteger(), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("source_url", sa.String(1024), nullable=True),
        sa.Column("owner_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_listings"),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_listings_owner_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("source_url", name="uq_listings_source_url"),
        sa.CheckConstraint("price > 0", name="ck_listings_price_positive"),
        sa.CheckConstraint(
            "condition IN ('new', 'like_new', 'used', 'broken')",
            name="ck_listings_condition_known",
        ),
        sa.CheckConstraint(
            "source IN ('user', 'lalafo', 'synthetic')", name="ck_listings_source_known"
        ),
        sa.CheckConstraint(
            "(source = 'user') = (owner_id IS NOT NULL)",
            name="ck_listings_owner_only_for_user",
        ),
    )
    op.create_index("ix_listings_category", "listings", ["category"])
    op.create_index("ix_listings_source", "listings", ["source"])
    op.create_index("ix_listings_owner_id", "listings", ["owner_id"])
    op.create_index("ix_listings_created_at", "listings", ["created_at"])


def downgrade() -> None:
    op.drop_table("listings")
    op.drop_table("users")
