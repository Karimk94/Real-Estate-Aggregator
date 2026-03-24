from fastapi import APIRouter, Depends, HTTPException, Query
from geoalchemy2.shape import to_shape
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import create_listing, create_zone, filter_properties, get_listing_by_id, get_listings, get_zones
from app.database import get_db
from app.schemas import (
    FilteredPropertyResponse,
    LifestyleZoneCreate,
    LifestyleZoneGeoResponse,
    LifestyleZoneResponse,
    PropertyFilterRequest,
    PropertyListingCreate,
    PropertyListingResponse,
)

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
