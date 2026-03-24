import random

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PropertyListing

DUBAI_AREAS = [
    {"name": "JLT", "lat_range": (25.0690, 25.0810), "lng_range": (55.1350, 55.1500)},
    {"name": "Dubai Marina", "lat_range": (25.0750, 25.0900), "lng_range": (55.1300, 55.1500)},
    {"name": "Barsha Heights", "lat_range": (25.0950, 25.1080), "lng_range": (55.1700, 55.1850)},
    {"name": "Downtown Dubai", "lat_range": (25.1880, 25.2020), "lng_range": (55.2650, 55.2820)},
    {"name": "Business Bay", "lat_range": (25.1750, 25.1900), "lng_range": (55.2550, 55.2750)},
]

PROPERTY_TYPES = ["apartment", "studio", "villa", "townhouse", "penthouse"]
TITLES = [
    "Modern Living Space", "Spacious Family Home", "Cozy Urban Retreat",
    "Luxury Skyline View", "Budget-Friendly Flat", "Premium Corner Unit",
    "Bright Open-Plan Suite", "High-Floor Panoramic", "Garden-Level Residence",
    "Renovated Designer Pad",
]


def generate_listing(area: dict | None = None) -> dict:
    if area is None:
        area = random.choice(DUBAI_AREAS)
    lat = round(random.uniform(*area["lat_range"]), 6)
    lng = round(random.uniform(*area["lng_range"]), 6)
    bedrooms = random.choice([0, 1, 1, 2, 2, 3, 4])
    base_price = {0: 45000, 1: 75000, 2: 120000, 3: 180000, 4: 280000}[bedrooms]
    price = round(base_price * random.uniform(0.85, 1.40), -3)
    return {
        "title": random.choice(TITLES),
        "description": f"{bedrooms}-bed in {area['name']}",
        "price": price,
        "bedrooms": bedrooms,
        "bathrooms": max(1, bedrooms),
        "area_sqft": round(random.uniform(400, 2500), 0),
        "property_type": random.choice(PROPERTY_TYPES),
        "listing_status": "active",
        "furnished": random.choice([True, False]),
        "source": "simulated_scraper",
        "latitude": lat,
        "longitude": lng,
    }


async def run_ingestion(db: AsyncSession, count: int = 20) -> list[PropertyListing]:
    listings = []
    for _ in range(count):
        data = generate_listing()
        lat = data.pop("latitude")
        lng = data.pop("longitude")
        data["location"] = f"SRID=4326;POINT({lng} {lat})"
        listing = PropertyListing(**data)
        db.add(listing)
        listings.append(listing)
    await db.commit()
    for listing in listings:
        await db.refresh(listing)
    return listings
