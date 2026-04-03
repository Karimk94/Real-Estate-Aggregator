import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
import logging
from geoalchemy2.shape import to_shape
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import create_listing, create_zone, filter_properties, get_listing_by_id, get_listings, get_zones
from app.database import get_db
from app.ingestion.pipeline import run_ingestion
from app.schemas import (
    CompareResponse,
    FilteredPropertyResponse,
    HourlyProfileResponse,
    LifestyleZoneCreate,
    LifestyleZoneGeoResponse,
    LifestyleZoneResponse,
    PointScoreResponse,
    PropertyFilterRequest,
    PropertyListingCreate,
    PropertyListingResponse,
)
from app.services.scoring import (
    compute_compare,
    compute_hourly_profile,
    compute_point_score,
    get_hotspot_stats,
    refresh_hotspot_profiles,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["properties"])


def _listing_to_response(listing) -> PropertyListingResponse:
    point = to_shape(listing.location)
    return PropertyListingResponse(
        id=listing.id,
        title=listing.title,
        description=listing.description,
        price=listing.price,
        bedrooms=listing.bedrooms,
        bathrooms=listing.bathrooms,
        area_sqft=listing.area_sqft,
        property_type=listing.property_type,
        listing_status=listing.listing_status,
        furnished=listing.furnished,
        chiller_free=listing.chiller_free,
        appliances_included=listing.appliances_included,
        bills_included=listing.bills_included,
        source=listing.source,
        latitude=point.y,
        longitude=point.x,
        created_at=listing.created_at,
    )


@router.get("/v1/properties", response_model=list[PropertyListingResponse])
async def list_properties(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    rows = await get_listings(db, limit=limit, offset=offset)
    return [_listing_to_response(r) for r in rows]


@router.get("/v1/properties/{listing_id}", response_model=PropertyListingResponse)
async def read_property(listing_id: int, db: AsyncSession = Depends(get_db)):
    listing = await get_listing_by_id(db, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Property listing not found")
    return _listing_to_response(listing)


@router.post("/v1/properties", response_model=PropertyListingResponse, status_code=201)
async def add_property(body: PropertyListingCreate, db: AsyncSession = Depends(get_db)):
    listing = await create_listing(db, body.model_dump())
    return _listing_to_response(listing)


@router.get("/v1/zones", response_model=list[LifestyleZoneGeoResponse])
async def list_zones(db: AsyncSession = Depends(get_db)):
    return await get_zones(db)


@router.post("/v1/zones", response_model=LifestyleZoneResponse, status_code=201)
async def add_zone(body: LifestyleZoneCreate, db: AsyncSession = Depends(get_db)):
    zone = await create_zone(db, body.model_dump())
    return LifestyleZoneResponse(
        id=zone.id,
        name=zone.name,
        density_score=zone.density_score,
        noise_score=zone.noise_score,
        walkability_score=zone.walkability_score,
        green_space_pct=zone.green_space_pct,
        metadata_json=zone.metadata_json,
        created_at=zone.created_at,
    )


@router.post("/properties/filter", response_model=list[FilteredPropertyResponse])
async def filter_properties_endpoint(
    body: PropertyFilterRequest, db: AsyncSession = Depends(get_db)
):
    rows = await filter_properties(db, body)
    return [
        FilteredPropertyResponse(
            listing=_listing_to_response(listing),
            zone_name=zone_name,
            zone_density=zone_density,
            zone_noise=zone_noise,
        )
        for listing, zone_name, zone_density, zone_noise in rows
    ]


@router.get("/v1/score/point", response_model=PointScoreResponse)
async def get_point_score(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    timestamp: str | None = Query(None, description="ISO-8601 datetime"),
    timezone: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    parsed_ts = None
    if timestamp:
        try:
            parsed_ts = datetime.datetime.fromisoformat(timestamp)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid timestamp format") from exc

    return await compute_point_score(
        db=db,
        latitude=lat,
        longitude=lng,
        timestamp=parsed_ts,
        timezone=timezone,
    )


@router.get("/v1/score/point/hourly-profile", response_model=HourlyProfileResponse)
async def get_hourly_profile(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    dow: int | None = Query(None, ge=0, le=6),
    timezone: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    return await compute_hourly_profile(
        db=db,
        latitude=lat,
        longitude=lng,
        dow=dow,
        timezone=timezone,
    )


@router.get("/v1/score/compare", response_model=CompareResponse)
async def compare_points(
    points: str = Query(..., description="Semicolon-separated lat,lng pairs. Max 5 points."),
    dow: int | None = Query(None, ge=0, le=6),
    timezone: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    parsed_points: list[tuple[float, float]] = []
    for raw_pair in points.split(";"):
        if not raw_pair.strip():
            continue
        try:
            lat_s, lng_s = raw_pair.split(",")
            parsed_points.append((float(lat_s.strip()), float(lng_s.strip())))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid points format") from exc

    if not parsed_points:
        raise HTTPException(status_code=400, detail="At least one point is required")

    return await compute_compare(
        db=db,
        points=parsed_points,
        dow=dow,
        timezone=timezone,
    )


@router.get("/v1/admin/hotspots")
async def admin_hotspots(
    limit: int = Query(10, ge=1, le=50),
):
    return get_hotspot_stats(limit=limit)


@router.post("/v1/admin/hotspots/refresh")
async def admin_refresh_hotspots(
    timezone: str | None = Query("Asia/Dubai"),
    db: AsyncSession = Depends(get_db),
):
    refreshed = await refresh_hotspot_profiles(db=db, timezone=timezone)
    return {
        "status": "ok",
        "refreshed": refreshed,
        "stats": get_hotspot_stats(limit=10),
    }


@router.post("/v1/ingest", response_model=list[PropertyListingResponse], status_code=201)
async def ingest_properties(
    count: int = Query(24, ge=1, le=100, description="Number of listings to fetch from Bayut14 API"),
    db: AsyncSession = Depends(get_db),
):
    """Trigger live ingestion from the Bayut14 API, regenerate zones, and persist to database."""
    from sqlalchemy import delete
    from app.models import PropertyListing as PL
    from app.ingestion.pipeline import auto_generate_zones

    try:
        # Clear old API data first
        result = await db.execute(delete(PL).where(PL.source == "bayut_api"))
        await db.commit()
        logger.info("Cleared %d old bayut_api listings", result.rowcount)

        listings = await run_ingestion(db, count=count)
        logger.info("Ingested %d live listings from Bayut14 API", len(listings))

        # Auto-generate zones from fresh property data
        zones_count = await auto_generate_zones(db, listings)
        logger.info("Auto-generated %d lifestyle zones", zones_count)

        return [_listing_to_response(listing) for listing in listings]
    except Exception as e:
        logger.exception("Ingestion failed: %s", e)
        raise HTTPException(status_code=502, detail=f"Failed to fetch from Bayut14 API: {str(e)}")
