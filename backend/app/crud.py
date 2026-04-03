import json

from geoalchemy2.functions import ST_AsGeoJSON, ST_DWithin, ST_GeomFromGeoJSON, ST_Intersects, ST_MakePoint, ST_SetSRID, ST_Within
from sqlalchemy import exists, func, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LifestyleZone, PropertyListing
from app.schemas import PropertyFilterRequest


async def get_zones(db: AsyncSession) -> list[dict]:
    stmt = select(
        LifestyleZone.id,
        LifestyleZone.name,
        LifestyleZone.density_score,
        LifestyleZone.noise_score,
        LifestyleZone.walkability_score,
        LifestyleZone.green_space_pct,
        LifestyleZone.metadata_json,
        func.ST_AsGeoJSON(LifestyleZone.geometry).label("geojson"),
    )
    result = await db.execute(stmt)
    rows = result.all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "density_score": r.density_score,
            "noise_score": r.noise_score,
            "walkability_score": r.walkability_score,
            "green_space_pct": r.green_space_pct,
            "metadata_json": r.metadata_json,
            "geojson": json.loads(r.geojson),
        }
        for r in rows
    ]


async def get_listings(db: AsyncSession, limit: int = 50, offset: int = 0) -> list[PropertyListing]:
    stmt = select(PropertyListing).order_by(PropertyListing.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_listing_by_id(db: AsyncSession, listing_id: int) -> PropertyListing | None:
    result = await db.execute(select(PropertyListing).where(PropertyListing.id == listing_id))
    return result.scalar_one_or_none()


async def create_listing(db: AsyncSession, data: dict) -> PropertyListing:
    lat = data.pop("latitude")
    lng = data.pop("longitude")
    data["location"] = f"SRID=4326;POINT({lng} {lat})"
    listing = PropertyListing(**data)
    db.add(listing)
    await db.commit()
    await db.refresh(listing)
    return listing


async def create_zone(db: AsyncSession, data: dict) -> LifestyleZone:
    wkt = data.pop("wkt")
    data["geometry"] = f"SRID=4326;{wkt}"
    zone = LifestyleZone(**data)
    db.add(zone)
    await db.commit()
    await db.refresh(zone)
    return zone


async def filter_properties(
    db: AsyncSession, filters: PropertyFilterRequest
) -> list[tuple[PropertyListing, str | None, int | None, int | None]]:
    zone_conditions = []
    if filters.max_density is not None:
        zone_conditions.append(LifestyleZone.density_score <= filters.max_density)
    if filters.max_noise is not None:
        zone_conditions.append(LifestyleZone.noise_score <= filters.max_noise)
    if filters.min_walkability is not None:
        zone_conditions.append(LifestyleZone.walkability_score >= filters.min_walkability)
    if filters.min_green_space_pct is not None:
        zone_conditions.append(LifestyleZone.green_space_pct >= filters.min_green_space_pct)

    passing_zones = (
        select(
            LifestyleZone.id,
            LifestyleZone.name,
            LifestyleZone.density_score,
            LifestyleZone.noise_score,
            LifestyleZone.geometry,
        )
        .where(*zone_conditions)
        .subquery("passing_zones")
    )

    stmt = (
        select(
            PropertyListing,
            passing_zones.c.name.label("zone_name"),
            passing_zones.c.density_score.label("zone_density"),
            passing_zones.c.noise_score.label("zone_noise"),
        )
        .outerjoin(
            passing_zones,
            ST_Intersects(PropertyListing.location, passing_zones.c.geometry),
        )
    )

    if zone_conditions:
        failing_zones = (
            select(LifestyleZone.geometry)
            .where(not_(LifestyleZone.id.in_(select(passing_zones.c.id))))
            .subquery("failing_zones")
        )
        fail_check = select(failing_zones.c.geometry).where(
            ST_Intersects(PropertyListing.location, failing_zones.c.geometry)
        )
        stmt = stmt.where(~exists(fail_check))

    if filters.latitude is not None and filters.longitude is not None and filters.radius_km is not None:
        point = ST_SetSRID(ST_MakePoint(filters.longitude, filters.latitude), 4326)
        stmt = stmt.where(ST_DWithin(PropertyListing.location, point, filters.radius_km * 1000, use_spheroid=True))

    if filters.price_min is not None:
        stmt = stmt.where(PropertyListing.price >= filters.price_min)
    if filters.price_max is not None:
        stmt = stmt.where(PropertyListing.price <= filters.price_max)
    if filters.bedrooms is not None:
        stmt = stmt.where(PropertyListing.bedrooms == filters.bedrooms)
    if filters.bathrooms is not None:
        stmt = stmt.where(PropertyListing.bathrooms == filters.bathrooms)
    if filters.property_type is not None:
        stmt = stmt.where(PropertyListing.property_type == filters.property_type)
    if filters.furnished is not None:
        stmt = stmt.where(PropertyListing.furnished == filters.furnished)
    if filters.chiller_free is not None:
        stmt = stmt.where(PropertyListing.chiller_free == filters.chiller_free)
    if filters.appliances_included is not None:
        stmt = stmt.where(PropertyListing.appliances_included == filters.appliances_included)
    if filters.bills_included is not None:
        stmt = stmt.where(PropertyListing.bills_included == filters.bills_included)

    if filters.commute_polygon is not None:
        commute_geom = ST_SetSRID(ST_GeomFromGeoJSON(json.dumps(filters.commute_polygon)), 4326)
        stmt = stmt.where(ST_Within(PropertyListing.location, commute_geom))

    stmt = stmt.order_by(PropertyListing.created_at.desc()).limit(filters.limit).offset(filters.offset)
    result = await db.execute(stmt)
    rows = result.all()
    return [(row[0], row[1], row[2], row[3]) for row in rows]
