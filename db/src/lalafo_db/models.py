"""SQLAlchemy ORM models for Lalafo listings, parsing runs, ML models, and AI bot predictions."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from lalafo_db.database import Base


class Source(Base):
    """Data origin for listings (e.g., lalafo, diesel, synthetic, manual)."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    listings: Mapped[list["Listing"]] = relationship(back_populates="source")
    scrape_runs: Mapped[list["ScrapeRun"]] = relationship(back_populates="source")


class Category(Base):
    """Hierarchical marketplace category with optional ML attribute schema."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    slug: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    attribute_schema: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default="{}", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    parent: Mapped["Category | None"] = relationship(
        remote_side="Category.id", back_populates="children"
    )
    children: Mapped[list["Category"]] = relationship(back_populates="parent")
    listings: Mapped[list["Listing"]] = relationship(back_populates="category")


class Location(Base):
    """Normalized city and district directory for Kyrgyzstan marketplaces."""

    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint("city", "district", "country_code", name="uq_locations_city_district_country"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    city: Mapped[str] = mapped_column(String(128), nullable=False)
    district: Mapped[str] = mapped_column(String(128), nullable=True)
    country_code: Mapped[str] = mapped_column(String(2), default="KG", server_default="KG", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    listings: Mapped[list["Listing"]] = relationship(back_populates="location")


class Listing(Base):
    """Marketplace listing used for ML training, baseline estimation, and AI bot lookups."""

    __tablename__ = "listings"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_listings_source_external_id"),
        CheckConstraint("price >= 0", name="price_non_negative"),
        CheckConstraint("price_kgs IS NULL OR price_kgs >= 0", name="price_kgs_non_negative"),
        CheckConstraint("images_count >= 0", name="images_count_non_negative"),
        Index("ix_listings_category_status", "category_id", "status"),
        Index("ix_listings_brand_condition", "brand", "condition"),
        Index("ix_listings_price_kgs", "price_kgs"),
        Index("ix_listings_created_at", "created_at"),
        Index("ix_listings_attributes_gin", "attributes", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False
    )
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("locations.id", ondelete="SET NULL"), nullable=True
    )

    brand: Mapped[str | None] = mapped_column(String(128), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    condition: Mapped[str] = mapped_column(
        String(32), default="used", server_default="used", nullable=False
    )

    price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="KGS", server_default="KGS", nullable=False)
    price_kgs: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    attributes: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default="{}", nullable=False
    )
    images_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    seller_type: Mapped[str] = mapped_column(
        String(32), default="private", server_default="private", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default="active", server_default="active", nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )

    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scraped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    source: Mapped["Source"] = relationship(back_populates="listings")
    category: Mapped["Category"] = relationship(back_populates="listings")
    location: Mapped["Location | None"] = relationship(back_populates="listings")
    price_history: Mapped[list["ListingPriceHistory"]] = relationship(
        back_populates="listing", cascade="all, delete-orphan"
    )
    predictions: Mapped[list["PricePrediction"]] = relationship(back_populates="listing")


class ListingPriceHistory(Base):
    """Historical price snapshots for tracking market trends and price drops."""

    __tablename__ = "listing_price_history"
    __table_args__ = (
        CheckConstraint("price >= 0", name="history_price_non_negative"),
        Index("ix_price_history_listing_recorded", "listing_id", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    listing_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("listings.id", ondelete="CASCADE"), nullable=False
    )
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="KGS", server_default="KGS", nullable=False)
    price_kgs: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    listing: Mapped["Listing"] = relationship(back_populates="price_history")


class ScrapeRun(Base):
    """Audit log for marketplace parsing and ingestion jobs."""

    __tablename__ = "scrape_runs"
    __table_args__ = (Index("ix_scrape_runs_source_started", "source_id", "started_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default="running", server_default="running", nullable=False
    )
    items_fetched: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    items_inserted: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    items_updated: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    source: Mapped["Source"] = relationship(back_populates="scrape_runs")


class MLModel(Base):
    """Registry of trained pricing models and evaluation metrics."""

    __tablename__ = "ml_models"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_ml_models_name_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default="{}", nullable=False
    )
    artifact_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    trained_on_rows: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    predictions: Mapped[list["PricePrediction"]] = relationship(back_populates="model")


class PricePrediction(Base):
    """Log of model and AI-bot price predictions for monitoring and retraining."""

    __tablename__ = "price_predictions"
    __table_args__ = (
        Index("ix_price_predictions_listing_id", "listing_id"),
        Index("ix_price_predictions_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    listing_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("listings.id", ondelete="SET NULL"), nullable=True
    )
    model_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("ml_models.id", ondelete="SET NULL"), nullable=True
    )
    input_features: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default="{}", nullable=False
    )
    predicted_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    price_min: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    price_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    market_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    user_feedback_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    listing: Mapped["Listing | None"] = relationship(back_populates="predictions")
    model: Mapped["MLModel | None"] = relationship(back_populates="predictions")
