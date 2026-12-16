"""Idempotent seed script for initial reference data and demo listings."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from lalafo_db.database import get_session
from lalafo_db.models import (
    Category,
    Listing,
    ListingPriceHistory,
    Location,
    MLModel,
    Source,
)


def get_or_create_source(
    session: Session, *, code: str, name: str, base_url: str | None = None
) -> Source:
    """Return an existing Source by code or create it."""
    source = session.scalar(select(Source).where(Source.code == code))
    if source is not None:
        return source
    source = Source(code=code, name=name, base_url=base_url)
    session.add(source)
    session.flush()
    return source


def get_or_create_category(
    session: Session,
    *,
    slug: str,
    name: str,
    parent: Category | None = None,
    attribute_schema: dict | None = None,
) -> Category:
    """Return an existing Category by slug or create it."""
    category = session.scalar(select(Category).where(Category.slug == slug))
    if category is not None:
        return category
    category = Category(
        slug=slug,
        name=name,
        parent_id=parent.id if parent else None,
        attribute_schema=attribute_schema or {},
    )
    session.add(category)
    session.flush()
    return category


def get_or_create_location(
    session: Session, *, city: str, district: str | None = None, country_code: str = "KG"
) -> Location:
    """Return an existing Location or create it."""
    stmt = select(Location).where(
        Location.city == city,
        Location.district.is_(None) if district is None else Location.district == district,
        Location.country_code == country_code,
    )
    location = session.scalar(stmt)
    if location is not None:
        return location
    location = Location(city=city, district=district, country_code=country_code)
    session.add(location)
    session.flush()
    return location


def run_seed() -> None:
    """Populate initial sources, categories, locations, ML model metadata, and demo listings."""
    with get_session() as session:
        lalafo_src = get_or_create_source(
            session, code="lalafo", name="Lalafo KG", base_url="https://lalafo.kg"
        )
        get_or_create_source(
            session, code="diesel", name="Diesel Forum", base_url="https://diesel.elcat.kg"
        )
        synthetic_src = get_or_create_source(
            session, code="synthetic", name="Synthetic Demo Dataset"
        )

        electronics = get_or_create_category(
            session,
            slug="electronics",
            name="Электроника",
            attribute_schema={"fields": ["brand", "model", "condition"]},
        )
        smartphones = get_or_create_category(
            session,
            slug="smartphones",
            name="Смартфоны",
            parent=electronics,
            attribute_schema={"fields": ["brand", "model", "storage_gb", "ram_gb", "battery_health"]},
        )
        apple_phones = get_or_create_category(
            session,
            slug="smartphones-apple",
            name="Apple",
            parent=smartphones,
            attribute_schema={"fields": ["model", "storage_gb", "battery_health", "color"]},
        )
        laptops = get_or_create_category(
            session,
            slug="laptops",
            name="Ноутбуки",
            parent=electronics,
            attribute_schema={"fields": ["brand", "model", "cpu", "ram_gb", "ssd_gb"]},
        )
        cars = get_or_create_category(
            session,
            slug="cars",
            name="Легковые авто",
            attribute_schema={"fields": ["brand", "model", "year", "mileage_km", "fuel_type"]},
        )

        bishkek = get_or_create_location(session, city="Бишкек")
        bishkek_center = get_or_create_location(session, city="Бишкек", district="Центр")
        get_or_create_location(session, city="Ош")

        model = session.scalar(
            select(MLModel).where(MLModel.name == "baseline_median", MLModel.version == "v1")
        )
        if model is None:
            session.add(
                MLModel(
                    name="baseline_median",
                    version="v1",
                    algorithm="category_brand_condition_median",
                    metrics={"status": "ready_for_baseline"},
                    is_active=True,
                )
            )

        demo_listings = [
            {
                "source_id": synthetic_src.id,
                "external_id": "demo-iphone-13-128",
                "title": "iPhone 13 128GB",
                "description": "Состояние хорошее, носился в чехле, аккумулятор 87%.",
                "category_id": apple_phones.id,
                "location_id": bishkek.id,
                "brand": "Apple",
                "model": "iPhone 13",
                "condition": "used",
                "price": Decimal("34000.00"),
                "currency": "KGS",
                "price_kgs": Decimal("34000.00"),
                "attributes": {"storage_gb": 128, "battery_health": 87, "color": "midnight"},
                "images_count": 4,
                "is_synthetic": True,
            },
            {
                "source_id": synthetic_src.id,
                "external_id": "demo-iphone-12-128",
                "title": "iPhone 12 128GB срочно",
                "description": "Без царапин, всё работает идеально.",
                "category_id": apple_phones.id,
                "location_id": bishkek_center.id,
                "brand": "Apple",
                "model": "iPhone 12",
                "condition": "used",
                "price": Decimal("24500.00"),
                "currency": "KGS",
                "price_kgs": Decimal("24500.00"),
                "attributes": {"storage_gb": 128, "battery_health": 84, "color": "black"},
                "images_count": 3,
                "is_synthetic": True,
            },
            {
                "source_id": synthetic_src.id,
                "external_id": "demo-macbook-air-m1",
                "title": "MacBook Air M1 8/256",
                "description": "Отличное состояние, 45 циклов зарядки.",
                "category_id": laptops.id,
                "location_id": bishkek.id,
                "brand": "Apple",
                "model": "MacBook Air M1",
                "condition": "used",
                "price": Decimal("52000.00"),
                "currency": "KGS",
                "price_kgs": Decimal("52000.00"),
                "attributes": {"cpu": "Apple M1", "ram_gb": 8, "ssd_gb": 256},
                "images_count": 5,
                "is_synthetic": True,
            },
            {
                "source_id": lalafo_src.id,
                "external_id": "demo-camry-2018",
                "title": "Toyota Camry 70 2018 2.5",
                "description": "Пробег 98 000 км, бензин, белый жемчуг.",
                "category_id": cars.id,
                "location_id": bishkek.id,
                "brand": "Toyota",
                "model": "Camry",
                "condition": "used",
                "price": Decimal("1850000.00"),
                "currency": "KGS",
                "price_kgs": Decimal("1850000.00"),
                "attributes": {"year": 2018, "mileage_km": 98000, "fuel_type": "petrol"},
                "images_count": 8,
                "is_synthetic": True,
            },
        ]

        for item in demo_listings:
            existing = session.scalar(
                select(Listing).where(
                    Listing.source_id == item["source_id"],
                    Listing.external_id == item["external_id"],
                )
            )
            if existing is None:
                listing = Listing(**item)
                session.add(listing)
                session.flush()
                session.add(
                    ListingPriceHistory(
                        listing_id=listing.id,
                        price=listing.price,
                        currency=listing.currency,
                        price_kgs=listing.price_kgs,
                    )
                )


if __name__ == "__main__":
    run_seed()
    print("Seed completed successfully.")
