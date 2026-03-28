import logging
import math

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import LifestyleZone, PropertyListing

logger = logging.getLogger(__name__)

BAYUT_SEARCH_URL = "https://{host}/search-property"

# ──────────────────── Lifestyle score heuristics ────────────────────
# These estimate area characteristics from property data patterns.
# More properties → denser area. Higher avg price → typically better maintained.

def _estimate_density(num_props: int) -> int:
    """More listings in an area = higher density / more crowded."""
    if num_props <= 1:
        return 25
    if num_props <= 3:
        return 40
    if num_props <= 6:
        return 55
    if num_props <= 10:
        return 70
    return 85


def _estimate_noise(num_props: int, avg_price: float) -> int:
    """Busier areas with cheaper properties tend to be noisier."""
    base = _estimate_density(num_props)
    # Cheaper areas are generally noisier (commercial/traffic heavy)
    if avg_price < 40000:
        return min(base + 15, 95)
    if avg_price < 80000:
        return base
    if avg_price < 150000:
        return max(base - 10, 15)
    return max(base - 20, 10)


def _estimate_walkability(avg_price: float) -> int:
    """Premium areas tend to have better walkability infrastructure."""
    if avg_price < 30000:
        return 30
    if avg_price < 60000:
        return 45
    if avg_price < 100000:
        return 60
    if avg_price < 200000:
        return 75
    return 85


def _estimate_green_space(avg_price: float, num_props: int) -> float:
    """Higher-end areas tend to have more green space."""
    if avg_price > 150000:
        return round(min(8.0 + num_props * 0.5, 25.0), 1)
    if avg_price > 80000:
        return round(min(5.0 + num_props * 0.3, 18.0), 1)
    if avg_price > 40000:
        return round(min(3.0 + num_props * 0.2, 12.0), 1)
    return round(min(1.5 + num_props * 0.1, 8.0), 1)


# ──────────────────── API fetch ────────────────────

async def fetch_live_api_properties(limit: int) -> list[dict]:
    """Fetch property listings from the Bayut14 RapidAPI endpoint."""
    url = BAYUT_SEARCH_URL.format(host=settings.rapidapi_host)
    headers = {
        "X-RapidAPI-Key": settings.rapidapi_key,
        "X-RapidAPI-Host": settings.rapidapi_host,
    }
    params = {
        "purpose": "for-rent",
        "location_ids": "5002",  # Dubai
        "page": 1,
        "sort_order": "latest",
    }

    logger.info("Fetching properties from %s with params %s", url, params)

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(url, headers=headers, params=params)
        if response.status_code != 200:
            logger.error("API error %d: %s", response.status_code, response.text[:500])
        response.raise_for_status()

    data = response.json()
    logger.info("API response keys: %s", list(data.keys()))

    if not data.get("success"):
        logger.error("API returned success=false: %s", data)
        return []

    properties = data.get("data", {}).get("properties", [])
    if not properties:
        logger.warning("No properties in API response")
        return []

    parsed: list[dict] = []

    for prop in properties[:limit]:
        # Extract geo coordinates
        geo = prop.get("geography") or {}
        lat = geo.get("lat")
        lng = geo.get("lng")
        if lat is None or lng is None:
            logger.warning("Skipping listing: missing geography — %s", prop.get("title"))
            continue

        # Extract price
        raw_price = prop.get("price")
        if not raw_price or float(raw_price) <= 0:
            logger.warning("Skipping listing: invalid price — %s", prop.get("title"))
            continue

        # Extract area
        raw_area = prop.get("area")
        if not raw_area or float(raw_area) <= 0:
            logger.warning("Skipping listing: invalid area — %s", prop.get("title"))
            continue

        # Extract title
        title_obj = prop.get("title")
        if isinstance(title_obj, dict):
            title = title_obj.get("en", "Untitled Property")
        elif isinstance(title_obj, str):
            title = title_obj
        else:
            title = "Untitled Property"
        if len(title) > 256:
            title = title[:256]

        # Extract description
        desc_obj = prop.get("description")
        if isinstance(desc_obj, dict):
            description = desc_obj.get("en", "")
        elif isinstance(desc_obj, str):
            description = desc_obj
        else:
            description = None

        # Extract property type from category
        category = prop.get("category")
        if isinstance(category, list) and len(category) > 0:
            specific = category[-1]
            property_type = (specific.get("nameSingular") or specific.get("name") or "unknown").lower()
        elif isinstance(category, dict):
            property_type = (category.get("nameSingular") or category.get("name") or "unknown").lower()
        else:
            property_type = "unknown"

        # Furnished status
        furnishing = prop.get("furnishingStatus", "")

        # ─── Extract area/community name from location hierarchy ───
        # location: [UAE, Dubai, Community, Sub-community/Building]
        # We want the community level (index 2) as the area name
        location_arr = prop.get("location") or []
        area_name = None
        if isinstance(location_arr, list) and len(location_arr) >= 3:
            loc_entry = location_arr[2]
            if isinstance(loc_entry, dict):
                name_val = loc_entry.get("name")
                if isinstance(name_val, dict):
                    area_name = name_val.get("en")
                elif isinstance(name_val, str):
                    area_name = name_val
        if not area_name:
            area_name = "Unknown Area"

        parsed.append({
            "title": title,
            "description": description,
            "price": float(raw_price),
            "bedrooms": int(prop.get("rooms") or 0),
            "bathrooms": int(prop.get("baths") or 1),
            "area_sqft": float(raw_area),
            "property_type": property_type,
            "listing_status": "active",
            "furnished": furnishing == "furnished",
            "source": "bayut_api",
            "latitude": float(lat),
            "longitude": float(lng),
            "area_name": area_name,
        })

    logger.info("Fetched %d valid listings from Bayut14 API (out of %d properties)", len(parsed), len(properties))
    return parsed


# ──────────────────── Ingestion ────────────────────

async def run_ingestion(db: AsyncSession, count: int = 20) -> list[PropertyListing]:
    """Fetch live data from Bayut14 API and persist to database.
    Returns a tuple of (listings, parsed_records) so area_name is available for zone generation.
    """
    records = await fetch_live_api_properties(limit=count)
    listings: list[PropertyListing] = []

    for data in records:
        lat = data.pop("latitude")
        lng = data.pop("longitude")
        # Keep area_name in the record for zone generation, but don't pass to model
        area_name = data.pop("area_name", "Unknown Area")
        data["location"] = f"SRID=4326;POINT({lng} {lat})"
        listing = PropertyListing(**data)
        db.add(listing)
        listings.append(listing)
        # Store area_name back for reference after commit
        listing._area_name = area_name
        listing._lat = lat
        listing._lng = lng
        listing._price = data["price"]

    await db.commit()
    for listing in listings:
        await db.refresh(listing)

    logger.info("Ingested %d listings into the database", len(listings))
    return listings


# ──────────────────── Dynamic zone generation ────────────────────

async def auto_generate_zones(db: AsyncSession, listings: list[PropertyListing]) -> int:
    """Auto-generate lifestyle zones from property data.

    Groups properties by area_name, creates bounding-box polygons,
    and estimates lifestyle scores from property characteristics.
    """
    # Clear ALL existing zones (fully dynamic — no static zones)
    result = await db.execute(delete(LifestyleZone))
    await db.commit()
    logger.info("Cleared %d existing zones", result.rowcount)

    # Group properties by area name
    area_groups: dict[str, list[dict]] = {}
    for listing in listings:
        area = getattr(listing, "_area_name", "Unknown Area")
        lat = getattr(listing, "_lat", None)
        lng = getattr(listing, "_lng", None)
        price = getattr(listing, "_price", 0)
        if lat is None or lng is None:
            continue
        if area not in area_groups:
            area_groups[area] = []
        area_groups[area].append({"lat": lat, "lng": lng, "price": price})

    if not area_groups:
        logger.warning("No area groups found — skipping zone generation")
        return 0

    zones_created = 0

    for area_name, props in area_groups.items():
        if not props:
            continue

        lats = [p["lat"] for p in props]
        lngs = [p["lng"] for p in props]
        prices = [p["price"] for p in props]

        # Compute bounding box with padding
        min_lat = min(lats)
        max_lat = max(lats)
        min_lng = min(lngs)
        max_lng = max(lngs)

        # Add padding (~500m) so the zone rectangle isn't too tight
        PAD = 0.005
        # For single-property areas, create a visible rectangle
        if max_lat - min_lat < 0.002:
            min_lat -= PAD
            max_lat += PAD
        else:
            min_lat -= PAD * 0.5
            max_lat += PAD * 0.5

        if max_lng - min_lng < 0.002:
            min_lng -= PAD
            max_lng += PAD
        else:
            min_lng -= PAD * 0.5
            max_lng += PAD * 0.5

        # Build WKT MULTIPOLYGON
        wkt = (
            f"MULTIPOLYGON((("
            f"{min_lng} {min_lat}, {max_lng} {min_lat}, "
            f"{max_lng} {max_lat}, {min_lng} {max_lat}, "
            f"{min_lng} {min_lat}"
            f")))"
        )

        num_props = len(props)
        avg_price = sum(prices) / num_props

        # Estimate lifestyle scores
        density = _estimate_density(num_props)
        noise = _estimate_noise(num_props, avg_price)
        walkability = _estimate_walkability(avg_price)
        green_space = _estimate_green_space(avg_price, num_props)

        zone = LifestyleZone(
            name=area_name,
            geometry=f"SRID=4326;{wkt}",
            density_score=density,
            noise_score=noise,
            walkability_score=walkability,
            green_space_pct=green_space,
            metadata_json={
                "auto_generated": True,
                "property_count": num_props,
                "avg_price": round(avg_price, 0),
                "price_range": [min(prices), max(prices)],
            },
        )
        db.add(zone)
        zones_created += 1

        logger.info(
            "Generated zone '%s': %d props, avg price %.0f AED, "
            "density=%d, noise=%d, walk=%d, green=%.1f%%",
            area_name, num_props, avg_price,
            density, noise, walkability, green_space,
        )

    await db.commit()
    logger.info("Auto-generated %d lifestyle zones from %d area groups", zones_created, len(area_groups))
    return zones_created
