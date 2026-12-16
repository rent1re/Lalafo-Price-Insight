"""Initial schema for Lalafo ML and AI bot database.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-16
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("base_url", sa.String(length=512), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_sources"),
        sa.UniqueConstraint("code", name="uq_sources_code"),
    )

    op.create_table(
        "categories",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("slug", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("attribute_schema", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["parent_id"], ["categories.id"], name="fk_categories_parent_id_categories", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_categories"),
        sa.UniqueConstraint("slug", name="uq_categories_slug"),
    )

    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("city", sa.String(length=128), nullable=False),
        sa.Column("district", sa.String(length=128), nullable=True),
        sa.Column("country_code", sa.String(length=2), server_default="KG", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_locations"),
        sa.UniqueConstraint("city", "district", "country_code", name="uq_locations_city_district_country"),
    )

    op.create_table(
        "ml_models",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("algorithm", sa.String(length=64), nullable=False),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("artifact_path", sa.String(length=512), nullable=True),
        sa.Column("trained_on_rows", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ml_models"),
        sa.UniqueConstraint("name", "version", name="uq_ml_models_name_version"),
    )

    op.create_table(
        "listings",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("external_id", sa.String(length=128), nullable=True),
        sa.Column("url", sa.String(length=1024), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=True),
        sa.Column("brand", sa.String(length=128), nullable=True),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("condition", sa.String(length=32), server_default="used", nullable=False),
        sa.Column("price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), server_default="KGS", nullable=False),
        sa.Column("price_kgs", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("attributes", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("images_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("seller_type", sa.String(length=32), server_default="private", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("price >= 0", name="ck_listings_price_non_negative"),
        sa.CheckConstraint("price_kgs IS NULL OR price_kgs >= 0", name="ck_listings_price_kgs_non_negative"),
        sa.CheckConstraint("images_count >= 0", name="ck_listings_images_count_non_negative"),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], name="fk_listings_category_id_categories", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["location_id"], ["locations.id"], name="fk_listings_location_id_locations", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], name="fk_listings_source_id_sources", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_listings"),
        sa.UniqueConstraint("source_id", "external_id", name="uq_listings_source_external_id"),
    )
    op.create_index("ix_listings_category_status", "listings", ["category_id", "status"], unique=False)
    op.create_index("ix_listings_brand_condition", "listings", ["brand", "condition"], unique=False)
    op.create_index("ix_listings_price_kgs", "listings", ["price_kgs"], unique=False)
    op.create_index("ix_listings_created_at", "listings", ["created_at"], unique=False)
    op.create_index(
        "ix_listings_attributes_gin",
        "listings",
        ["attributes"],
        unique=False,
        postgresql_using="gin",
    )

    op.create_table(
        "listing_price_history",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("listing_id", sa.BigInteger(), nullable=False),
        sa.Column("price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), server_default="KGS", nullable=False),
        sa.Column("price_kgs", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("price >= 0", name="ck_listing_price_history_history_price_non_negative"),
        sa.ForeignKeyConstraint(["listing_id"], ["listings.id"], name="fk_listing_price_history_listing_id_listings", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_listing_price_history"),
    )
    op.create_index("ix_price_history_listing_recorded", "listing_price_history", ["listing_id", "recorded_at"], unique=False)

    op.create_table(
        "scrape_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="running", nullable=False),
        sa.Column("items_fetched", sa.Integer(), server_default="0", nullable=False),
        sa.Column("items_inserted", sa.Integer(), server_default="0", nullable=False),
        sa.Column("items_updated", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], name="fk_scrape_runs_source_id_sources", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_scrape_runs"),
    )
    op.create_index("ix_scrape_runs_source_started", "scrape_runs", ["source_id", "started_at"], unique=False)

    op.create_table(
        "price_predictions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("listing_id", sa.BigInteger(), nullable=True),
        sa.Column("model_id", sa.Integer(), nullable=True),
        sa.Column("input_features", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("predicted_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("price_min", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("price_max", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("market_label", sa.String(length=32), nullable=True),
        sa.Column("user_feedback_price", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["listing_id"], ["listings.id"], name="fk_price_predictions_listing_id_listings", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["model_id"], ["ml_models.id"], name="fk_price_predictions_model_id_ml_models", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_price_predictions"),
    )
    op.create_index("ix_price_predictions_listing_id", "price_predictions", ["listing_id"], unique=False)
    op.create_index("ix_price_predictions_created_at", "price_predictions", ["created_at"], unique=False)

    op.execute(
        """
        CREATE OR REPLACE VIEW v_ml_training_dataset AS
        SELECT
            l.id AS listing_id,
            s.code AS source_code,
            c.slug AS category_slug,
            c.name AS category_name,
            pc.slug AS parent_category_slug,
            loc.city,
            loc.district,
            l.title,
            l.description,
            l.brand,
            l.model,
            l.condition,
            l.price,
            l.currency,
            l.price_kgs,
            l.attributes,
            l.images_count,
            l.seller_type,
            l.status,
            l.is_synthetic,
            l.published_at,
            l.created_at
        FROM listings l
        JOIN sources s ON s.id = l.source_id
        JOIN categories c ON c.id = l.category_id
        LEFT JOIN categories pc ON pc.id = c.parent_id
        LEFT JOIN locations loc ON loc.id = l.location_id
        WHERE l.status <> 'deleted';
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_ml_training_dataset;")
    op.drop_index("ix_price_predictions_created_at", table_name="price_predictions")
    op.drop_index("ix_price_predictions_listing_id", table_name="price_predictions")
    op.drop_table("price_predictions")

    op.drop_index("ix_scrape_runs_source_started", table_name="scrape_runs")
    op.drop_table("scrape_runs")

    op.drop_index("ix_price_history_listing_recorded", table_name="listing_price_history")
    op.drop_table("listing_price_history")

    op.drop_index("ix_listings_attributes_gin", table_name="listings")
    op.drop_index("ix_listings_created_at", table_name="listings")
    op.drop_index("ix_listings_price_kgs", table_name="listings")
    op.drop_index("ix_listings_brand_condition", table_name="listings")
    op.drop_index("ix_listings_category_status", table_name="listings")
    op.drop_table("listings")

    op.drop_table("ml_models")
    op.drop_table("locations")
    op.drop_table("categories")
    op.drop_table("sources")
