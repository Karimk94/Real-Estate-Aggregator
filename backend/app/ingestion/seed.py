import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.models import Base, LifestyleZone, PropertyListing

ZONES = [
    {
        "name": "JLT",
        "wkt": "MULTIPOLYGON(((55.1350 25.0690, 55.1500 25.0690, 55.1500 25.0810, 55.1350 25.0810, 55.1350 25.0690)))",
        "density_score": 55,
        "noise_score": 45,
        "walkability_score": 70,
        "green_space_pct": 12.0,
        "metadata_json": {"district": "Jumeirah Lakes Towers", "established": 2006},
    },
    {
        "name": "Dubai Marina",
        "wkt": "MULTIPOLYGON(((55.1300 25.0750, 55.1500 25.0750, 55.1500 25.0900, 55.1300 25.0900, 55.1300 25.0750)))",
        "density_score": 65,
        "noise_score": 60,
        "walkability_score": 80,
        "green_space_pct": 8.0,
        "metadata_json": {"district": "Dubai Marina", "established": 2003},
    },
    {
        "name": "Barsha Heights",
        "wkt": "MULTIPOLYGON(((55.1700 25.0950, 55.1850 25.0950, 55.1850 25.1080, 55.1700 25.1080, 55.1700 25.0950)))",
        "density_score": 85,
        "noise_score": 80,
        "walkability_score": 40,
        "green_space_pct": 3.0,
        "metadata_json": {"district": "Barsha Heights (TECOM)", "established": 2002},
    },
    {
        "name": "Downtown Dubai",
        "wkt": "MULTIPOLYGON(((55.2650 25.1880, 55.2820 25.1880, 55.2820 25.2020, 55.2650 25.2020, 55.2650 25.1880)))",
        "density_score": 60,
        "noise_score": 55,
        "walkability_score": 85,
        "green_space_pct": 15.0,
        "metadata_json": {"district": "Downtown Dubai", "established": 2004},
    },
    {
        "name": "Business Bay",
        "wkt": "MULTIPOLYGON(((55.2550 25.1750, 55.2750 25.1750, 55.2750 25.1900, 55.2550 25.1900, 55.2550 25.1750)))",
        "density_score": 58,
        "noise_score": 50,
        "walkability_score": 65,
        "green_space_pct": 10.0,
        "metadata_json": {"district": "Business Bay", "established": 2005},
    },
]

LISTINGS = [
    {
        "title": "Budget Studio in JLT",
        "description": "Compact studio near metro",
        "price": 48000, "bedrooms": 0, "bathrooms": 1, "area_sqft": 420,
        "property_type": "studio", "listing_status": "active",
        "furnished": True, "source": "seed",
        "lat": 25.0745, "lng": 55.1420,
    },
    {
        "title": "Modern 1-Bed JLT Cluster",
        "description": "Bright 1-bedroom in JLT cluster",
        "price": 105000, "bedrooms": 1, "bathrooms": 1, "area_sqft": 850,
        "property_type": "apartment", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.0760, "lng": 55.1440,
    },
    {
        "title": "Spacious 2-Bed Marina View",
        "description": "Full Marina view apartment",
        "price": 140000, "bedrooms": 2, "bathrooms": 2, "area_sqft": 1250,
        "property_type": "apartment", "listing_status": "active",
        "furnished": True, "source": "seed",
        "lat": 25.0800, "lng": 55.1380,
    },
    {
        "title": "Unfurnished 1-Bed Marina Walk",
        "description": "1BR near Marina Walk",
        "price": 102000, "bedrooms": 1, "bathrooms": 1, "area_sqft": 780,
        "property_type": "apartment", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.0830, "lng": 55.1400,
    },
    {
        "title": "Cozy 1-Bed Barsha Heights",
        "description": "Affordable 1-bed in Barsha Heights (TECOM area)",
        "price": 105000, "bedrooms": 1, "bathrooms": 1, "area_sqft": 800,
        "property_type": "apartment", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.1010, "lng": 55.1770,
    },
    {
        "title": "Studio in Barsha Heights",
        "description": "Furnished studio TECOM",
        "price": 55000, "bedrooms": 0, "bathrooms": 1, "area_sqft": 450,
        "property_type": "studio", "listing_status": "active",
        "furnished": True, "source": "seed",
        "lat": 25.1000, "lng": 55.1800,
    },
    {
        "title": "Luxury 2-Bed Downtown",
        "description": "Burj Khalifa views",
        "price": 200000, "bedrooms": 2, "bathrooms": 2, "area_sqft": 1400,
        "property_type": "apartment", "listing_status": "active",
        "furnished": True, "source": "seed",
        "lat": 25.1950, "lng": 55.2740,
    },
    {
        "title": "1-Bed Downtown Fountain View",
        "description": "Unit with fountain views",
        "price": 110000, "bedrooms": 1, "bathrooms": 1, "area_sqft": 750,
        "property_type": "apartment", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.1940, "lng": 55.2720,
    },
    {
        "title": "Business Bay Canal View",
        "description": "Modern 1BR overlooking canal",
        "price": 95000, "bedrooms": 1, "bathrooms": 1, "area_sqft": 700,
        "property_type": "apartment", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.1820, "lng": 55.2650,
    },
    {
        "title": "Penthouse Business Bay",
        "description": "Luxury penthouse with rooftop terrace",
        "price": 350000, "bedrooms": 4, "bathrooms": 4, "area_sqft": 3200,
        "property_type": "penthouse", "listing_status": "active",
        "furnished": True, "source": "seed",
        "lat": 25.1850, "lng": 55.2680,
    },
    {
        "title": "3-Bed Villa JLT",
        "description": "Rare villa-style unit",
        "price": 210000, "bedrooms": 3, "bathrooms": 3, "area_sqft": 2100,
        "property_type": "villa", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.0780, "lng": 55.1460,
    },
    {
        "title": "Furnished 1-Bed Business Bay",
        "description": "Move-in ready",
        "price": 108000, "bedrooms": 1, "bathrooms": 1, "area_sqft": 720,
        "property_type": "apartment", "listing_status": "active",
        "furnished": True, "source": "seed",
        "lat": 25.1830, "lng": 55.2620,
    },
    {
        "title": "Renovated 2-Bed Barsha Heights",
        "description": "Renovated 2BR in TECOM prime location",
        "price": 130000, "bedrooms": 2, "bathrooms": 2, "area_sqft": 1100,
        "property_type": "apartment", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.1020, "lng": 55.1780,
    },
    {
        "title": "Compact Studio Marina",
        "description": "Entry-level Marina studio",
        "price": 52000, "bedrooms": 0, "bathrooms": 1, "area_sqft": 400,
        "property_type": "studio", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.0820, "lng": 55.1420,
    },
    {
        "title": "Downtown 1-Bed Old Town",
        "description": "Old Town charm near Souk",
        "price": 100000, "bedrooms": 1, "bathrooms": 1, "area_sqft": 680,
        "property_type": "apartment", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.1960, "lng": 55.2780,
    },
    {
        "title": "2-Bed Business Bay Tower",
        "description": "Mid-floor tower unit",
        "price": 155000, "bedrooms": 2, "bathrooms": 2, "area_sqft": 1150,
        "property_type": "apartment", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.1800, "lng": 55.2700,
    },
    {
        "title": "Furnished Studio Downtown",
        "description": "Fully furnished studio walk to mall",
        "price": 70000, "bedrooms": 0, "bathrooms": 1, "area_sqft": 480,
        "property_type": "studio", "listing_status": "active",
        "furnished": True, "source": "seed",
        "lat": 25.1970, "lng": 55.2760,
    },
    {
        "title": "High-Floor 1-Bed JLT",
        "description": "Lake view 1BR",
        "price": 98000, "bedrooms": 1, "bathrooms": 1, "area_sqft": 820,
        "property_type": "apartment", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.0770, "lng": 55.1480,
    },
    {
        "title": "Marina Townhouse",
        "description": "Rare townhouse in Marina promenade",
        "price": 280000, "bedrooms": 3, "bathrooms": 3, "area_sqft": 2400,
        "property_type": "townhouse", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.0850, "lng": 55.1370,
    },
    {
        "title": "Budget 1-Bed Barsha Heights",
        "description": "Most affordable 1BR in TECOM",
        "price": 78000, "bedrooms": 1, "bathrooms": 1, "area_sqft": 650,
        "property_type": "apartment", "listing_status": "active",
        "furnished": False, "source": "seed",
        "lat": 25.0990, "lng": 55.1750,
    },
]


async def seed_database():
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        for z in ZONES:
            z_copy = {k: v for k, v in z.items() if k != "wkt"}
            zone = LifestyleZone(**z_copy, geometry=f"SRID=4326;{z['wkt']}")
            db.add(zone)
        await db.commit()
        print(f"Inserted {len(ZONES)} lifestyle zones")

    async with session_factory() as db:
        for l_data in LISTINGS:
            l_copy = {k: v for k, v in l_data.items() if k not in ("lat", "lng")}
            listing = PropertyListing(**l_copy, location=f"SRID=4326;POINT({l_data['lng']} {l_data['lat']})")
            db.add(listing)
        await db.commit()
        print(f"Inserted {len(LISTINGS)} property listings")

    print("\n--- Running default test query ---")
    print("Criteria: unfurnished, 1-bed apartment, price 95k-115k AED, max_density=70, max_noise=65")
    print("Expected: Barsha Heights listings EXCLUDED (density=85 > 70, noise=80 > 65)\n")

    from app.crud import filter_properties
    from app.schemas import PropertyFilterRequest

    test_filters = PropertyFilterRequest(
        bedrooms=1,
        furnished=False,
        property_type="apartment",
        price_min=95000,
        price_max=115000,
        max_density=70,
        max_noise=65,
    )

    async with session_factory() as db:
        results = await filter_properties(db, test_filters)

    if not results:
        print("No results found.")
    else:
        print(f"Found {len(results)} matching properties:\n")
        for listing, zone_name, zone_density, zone_noise in results:
            print(f"  [{listing.id}] {listing.title}")
            print(f"      Price: {listing.price:,.0f} AED | Beds: {listing.bedrooms} | Furnished: {listing.furnished}")
            print(f"      Zone: {zone_name or 'N/A'} (density={zone_density or 'N/A'}, noise={zone_noise or 'N/A'})")
            print()

    barsha_in_results = any("Barsha" in (zn or "") for _, zn, _, _ in results)
    if barsha_in_results:
        print("FAIL: Barsha Heights listing was NOT filtered out!")
    else:
        print("PASS: Barsha Heights listings correctly excluded due to high density/noise scores")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_database())
