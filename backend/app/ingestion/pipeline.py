import logging
import math
import re
import asyncio
from collections.abc import Callable

import httpx
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon, shape
from shapely.ops import unary_union
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import LifestyleZone, PropertyListing
from app.services.google_maps import reverse_geocode
from app.services.openstreetmap import get_boundary_polygon

logger = logging.getLogger(__name__)

BAYUT_SEARCH_URL = "https://{host}/search-property"


def _extract_area_from_address(address: str | None) -> str | None:
    if not address:
        return None
    parts = [p.strip() for p in address.split(",") if p.strip()]
    if not parts:
        return None

    # Prefer token directly before "Dubai" when present.
    for idx, token in enumerate(parts):
        if token.lower() == "dubai" and idx > 0:
            candidate = parts[idx - 1]
            if candidate and len(candidate) >= 3:
                return candidate

    # Otherwise prefer second token (street, area, city pattern).
    if len(parts) >= 2:
        return parts[1]
    return parts[0]


def extract_amenities_from_text(description: str) -> dict:
    text = re.sub(r"[\s\-_\/]+", " ", (description or "").lower()).strip()

    chiller_patterns = [
        r"\bchiller\s*free\b",
        r"\bfree\s*chiller\b",
        r"\bac\s*(included|inclusive)\b",
        r"\bair\s*conditioning\s*(included|inclusive)\b",
        r"\bdewa?\s*(and|&)\s*chiller\s*(included|inclusive|free)\b",
        r"\ball\s*inclusive\b.*\bchiller\b",
        r"\bchiller\s*(included|inclusive)\b",
    ]

    appliance_patterns = [
        r"\bwhite\s*goods\b",
        r"\bkitchen\s*appliances?\b",
        r"\bappliances?\s*(included|inclusive)\b",
        r"\bfully\s*equipped\s*kitchen\b",
        r"\bkitchen\s*(fully\s*)?(equipped|fitted)\b",
        r"\bwith\s*appliances?\b",
        r"\bbrand\s*new\s*appliances?\b",
        r"\bmajor\s*appliances?\b",
    ]

    bills_patterns = [
        r"\bbills?\s*(included|inclusive)\b",
        r"\ball\s*bills?\s*(included|inclusive)\b",
        r"\butilities?\s*(included|inclusive)\b",
        r"\bdewa\s*(included|inclusive)\b",
        r"\binternet\s*(included|inclusive)\b",
        r"\bwi\s*fi\s*(included|inclusive)\b",
        r"\bno\s*utility\s*bills?\b",
        r"\bservice\s*charges?\s*(included|inclusive)\b",
    ]

    return {
        "chiller_free": any(re.search(pattern, text) for pattern in chiller_patterns),
        "appliances_included": any(re.search(pattern, text) for pattern in appliance_patterns),
        "bills_included": any(re.search(pattern, text) for pattern in bills_patterns),
    }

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

def _parse_bayut_property(prop: dict, source_label: str = "bayut_api") -> dict | None:
    """Normalize one Bayut record into PropertyListing-compatible payload."""
    geo = prop.get("geography") or {}
    lat = geo.get("lat")
    lng = geo.get("lng")
    if lat is None or lng is None:
        return None

    raw_price = prop.get("price")
    if not raw_price or float(raw_price) <= 0:
        return None

    raw_area = prop.get("area")
    if not raw_area or float(raw_area) <= 0:
        return None

    title_obj = prop.get("title")
    if isinstance(title_obj, dict):
        title = title_obj.get("en", "Untitled Property")
    elif isinstance(title_obj, str):
        title = title_obj
    else:
        title = "Untitled Property"
    if len(title) > 256:
        title = title[:256]

    desc_obj = prop.get("description")
    if isinstance(desc_obj, dict):
        description = desc_obj.get("en", "")
    elif isinstance(desc_obj, str):
        description = desc_obj
    else:
        description = None

    amenities = extract_amenities_from_text(description or "")

    category = prop.get("category")
    if isinstance(category, list) and len(category) > 0:
        specific = category[-1]
        property_type = (specific.get("nameSingular") or specific.get("name") or "unknown").lower()
    elif isinstance(category, dict):
        property_type = (category.get("nameSingular") or category.get("name") or "unknown").lower()
    else:
        property_type = "unknown"

    furnishing = prop.get("furnishingStatus", "")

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

    return {
        "title": title,
        "description": description,
        "price": float(raw_price),
        "bedrooms": int(prop.get("rooms") or 0),
        "bathrooms": int(prop.get("baths") or 1),
        "area_sqft": float(raw_area),
        "property_type": property_type,
        "listing_status": "active",
        "furnished": furnishing == "furnished",
        "chiller_free": amenities["chiller_free"],
        "appliances_included": amenities["appliances_included"],
        "bills_included": amenities["bills_included"],
        "source": source_label,
        "latitude": float(lat),
        "longitude": float(lng),
        "area_name": area_name,
    }


async def fetch_bayut14_properties(limit: int, purpose: str) -> list[dict]:
    """Fetch property listings from Bayut14 across multiple pages and sort orders."""
    url = BAYUT_SEARCH_URL.format(host=settings.rapidapi_host)
    headers = {
        "X-RapidAPI-Key": settings.rapidapi_key,
        "X-RapidAPI-Host": settings.rapidapi_host,
    }
    if not settings.rapidapi_key:
        logger.warning("RAPIDAPI_KEY is empty. Skipping live ingestion.")
        return []

    parsed: list[dict] = []
    seen_keys: set[str] = set()
    area_hint_cache: dict[tuple[float, float], str | None] = {}
    google_lookups = 0
    unknown_area_count = 0
    unknown_area_resolved = 0
    max_google_lookups = max(0, settings.ingestion_google_reverse_geocode_limit)
    max_pages = max(1, settings.ingestion_max_pages)
    sort_orders = [s.strip() for s in settings.ingestion_sort_orders.split(",") if s.strip()]
    if not sort_orders:
        sort_orders = ["latest"]

    async with httpx.AsyncClient(timeout=30.0) as client:
        for sort_order in sort_orders:
            if len(parsed) >= limit:
                break

            for page in range(1, max_pages + 1):
                if len(parsed) >= limit:
                    break

                params = {
                    "purpose": purpose,
                    "location_ids": "5002",  # Dubai
                    "page": page,
                    "sort_order": sort_order,
                }

                logger.info("Fetching Bayut purpose=%s sort=%s page %d/%d", purpose, sort_order, page, max_pages)

                try:
                    response = await client.get(url, headers=headers, params=params)
                    if response.status_code != 200:
                        logger.error(
                            "API page %d error %d (sort=%s): %s",
                            page,
                            response.status_code,
                            sort_order,
                            response.text[:500],
                        )
                        break
                    response.raise_for_status()
                    data = response.json()
                except Exception as exc:
                    logger.warning("Bayut request failed on page %d (sort=%s): %s", page, sort_order, exc)
                    break

                if not data.get("success"):
                    logger.warning("Bayut returned success=false on page %d (sort=%s)", page, sort_order)
                    break

                properties = data.get("data", {}).get("properties", [])
                if not properties:
                    logger.info("No more properties returned at page %d (sort=%s)", page, sort_order)
                    break

                for prop in properties:
                    if len(parsed) >= limit:
                        break

                    normalized = _parse_bayut_property(prop=prop, source_label="bayut_api")
                    if not normalized:
                        continue

                    listing_id = str(prop.get("id") or "")
                    dedupe_key = listing_id or (
                        f"{round(float(normalized['latitude']), 6)}:"
                        f"{round(float(normalized['longitude']), 6)}:"
                        f"{normalized['title'].lower()}"
                    )
                    if dedupe_key in seen_keys:
                        continue
                    seen_keys.add(dedupe_key)

                    if normalized["area_name"] == "Unknown Area" and max_google_lookups > 0:
                        unknown_area_count += 1
                        lat = float(normalized["latitude"])
                        lng = float(normalized["longitude"])
                        cache_key = (round(lat, 4), round(lng, 4))
                        resolved_area = area_hint_cache.get(cache_key)

                        if resolved_area is None and google_lookups < max_google_lookups:
                            try:
                                address = await reverse_geocode(lat=lat, lng=lng)
                                resolved_area = _extract_area_from_address(address)
                            except Exception:
                                resolved_area = None
                            area_hint_cache[cache_key] = resolved_area
                            google_lookups += 1

                        if resolved_area:
                            normalized["area_name"] = resolved_area
                            unknown_area_resolved += 1

                    elif normalized["area_name"] == "Unknown Area":
                        unknown_area_count += 1

                    parsed.append(normalized)

    logger.info("Fetched %d valid unique listings from Bayut14", len(parsed))
    logger.info(
        "Bayut area enrichment: unknown=%d, resolved_by_google=%d, remaining_unknown=%d, google_calls=%d/%d",
        unknown_area_count,
        unknown_area_resolved,
        max(unknown_area_count - unknown_area_resolved, 0),
        google_lookups,
        max_google_lookups,
    )
    return parsed


async def fetch_live_api_properties(limit: int) -> list[dict]:
    """Fetch property listings from configured providers."""
    provider_names = [p.strip().lower() for p in settings.ingestion_sources.split(",") if p.strip()]
    if not provider_names:
        provider_names = ["bayut14"]

    providers: dict[str, Callable[[int], "object"]] = {
        "bayut14": lambda provider_limit: fetch_bayut14_properties(
            limit=provider_limit,
            purpose=settings.ingestion_purpose,
        ),
    }

    selected = [name for name in provider_names if name in providers]
    unsupported = [name for name in provider_names if name not in providers]
    if unsupported:
        logger.warning("Unsupported ingestion providers ignored: %s", ", ".join(unsupported))

    if not selected:
        logger.warning("No supported ingestion providers configured")
        return []

    per_provider_limit = max(1, math.ceil(limit / len(selected)))
    merged: list[dict] = []
    seen: set[str] = set()

    for provider_name in selected:
        fetcher = providers[provider_name]
        try:
            rows = await fetcher(per_provider_limit)
        except Exception as exc:
            logger.warning("Provider '%s' failed: %s", provider_name, exc)
            continue

        for row in rows:
            if len(merged) >= limit:
                break
            dedupe_key = (
                f"{round(float(row['latitude']), 6)}:"
                f"{round(float(row['longitude']), 6)}:"
                f"{row['title'].lower()}:{int(float(row['price']))}"
            )
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            merged.append(row)

    logger.info("Merged %d listings from providers=%s", len(merged), ",".join(selected))
    return merged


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

async def _fetch_zone_osm_metrics(
    area_name: str,
    boundary_data: dict,
) -> dict[str, float | int] | None:
    area_id = boundary_data.get("area_id")
    geojson = boundary_data.get("geojson")
    if area_id is None or geojson is None:
        return None

    boundary_shape = shape(geojson)
    if isinstance(boundary_shape, Polygon):
        boundary_shape = MultiPolygon([boundary_shape])
    elif not isinstance(boundary_shape, MultiPolygon):
        return None

    centroid = boundary_shape.centroid
    area_m2 = boundary_shape.area * 111320.0 * 111320.0 * math.cos(math.radians(centroid.y))
    if area_m2 <= 0:
        return None

    query = f"""
    [out:json][timeout:50];
    area({int(area_id)})->.zone;
    (
      nwr["landuse"="construction"](area.zone)->.construction;
      way["highway"~"^(motorway|trunk)$"](area.zone)->.major_highways;
      nwr["amenity"~"^(nightclub|bar|restaurant|cafe|fast_food|pub)$"](area.zone)->.commercial;
      way["highway"~"^(footway|pedestrian|path|living_street)$"](area.zone)->.walkways;
      nwr["highway"="bus_stop"](area.zone)->.bus_stops;
      nwr["railway"~"^(station|halt|tram_stop)$"](area.zone)->.rail_stops;
      way["leisure"="park"](area.zone)->.green_ways;
      way["landuse"~"^(grass|recreation_ground|forest|meadow|village_green)$"](area.zone)->.green_landuse;
      relation["leisure"="park"](area.zone)->.green_relations;
      relation["landuse"~"^(grass|recreation_ground|forest|meadow|village_green)$"](area.zone)->.green_relations_landuse;
    );
    (
      .construction;
      .major_highways;
      .commercial;
      .walkways;
      .bus_stops;
      .rail_stops;
    );
    out body center qt;
    (
      .green_ways;
      .green_landuse;
      .green_relations;
      .green_relations_landuse;
    );
    out geom qt;
    """

    endpoints = [settings.osm_overpass_url]
    endpoints.extend(
        [u.strip() for u in settings.osm_overpass_fallback_urls.split(",") if u.strip()]
    )
    unique_endpoints = list(dict.fromkeys(endpoints))

    data = None
    max_retries = max(0, settings.osm_overpass_max_retries)
    base_backoff = max(0.1, settings.osm_overpass_backoff_seconds)

    async with httpx.AsyncClient(timeout=60.0) as client:
        for endpoint in unique_endpoints:
            for attempt in range(max_retries + 1):
                try:
                    resp = await client.post(endpoint, data={"data": query})
                    resp.raise_for_status()
                    data = resp.json()
                    break
                except Exception as exc:
                    is_last_attempt = attempt == max_retries
                    if not is_last_attempt:
                        wait_s = base_backoff * (2 ** attempt)
                        logger.warning(
                            "Overpass failed for '%s' via %s (attempt %d/%d): %s; retrying in %.1fs",
                            area_name,
                            endpoint,
                            attempt + 1,
                            max_retries + 1,
                            exc,
                            wait_s,
                        )
                        await asyncio.sleep(wait_s)
                        continue
                    logger.warning(
                        "Overpass exhausted for '%s' via %s after %d attempts: %s",
                        area_name,
                        endpoint,
                        max_retries + 1,
                        exc,
                    )
            if data is not None:
                break

    if data is None:
        logger.warning("Verified OSM metrics unavailable for '%s' across all Overpass endpoints", area_name)
        return None

    construction_count = 0
    major_highway_count = 0
    commercial_count = 0
    walkway_count = 0
    transit_count = 0
    nearest_construction_m: float | None = None
    nearest_highway_m: float | None = None
    green_geometries = []

    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        lat = el.get("lat")
        lng = el.get("lon")
        center = el.get("center") or {}
        if lat is None:
            lat = center.get("lat")
        if lng is None:
            lng = center.get("lon")

        if tags.get("landuse") == "construction":
            construction_count += 1
        if tags.get("highway") in {"motorway", "trunk"}:
            major_highway_count += 1
        if tags.get("amenity") in {"nightclub", "bar", "restaurant", "cafe", "fast_food", "pub"}:
            commercial_count += 1
        if tags.get("highway") in {"footway", "pedestrian", "path", "living_street"}:
            walkway_count += 1
        if tags.get("highway") == "bus_stop" or tags.get("railway") in {"station", "halt", "tram_stop"}:
            transit_count += 1

        geometry_points = el.get("geometry")
        if geometry_points and len(geometry_points) >= 4:
            coords = [(point["lon"], point["lat"]) for point in geometry_points]
            if coords[0] == coords[-1]:
                try:
                    feature_shape = Polygon(coords)
                    if feature_shape.is_valid and not feature_shape.is_empty:
                        green_geometries.append(feature_shape)
                except Exception:
                    pass

        if lat is None or lng is None:
            continue

        lat_km = (lat - centroid.y) * 111.32
        lng_km = (lng - centroid.x) * 111.32 * math.cos(math.radians(centroid.y))
        distance_m = math.sqrt(lat_km * lat_km + lng_km * lng_km) * 1000.0

        if tags.get("landuse") == "construction":
            if nearest_construction_m is None or distance_m < nearest_construction_m:
                nearest_construction_m = distance_m
        if tags.get("highway") in {"motorway", "trunk"}:
            if nearest_highway_m is None or distance_m < nearest_highway_m:
                nearest_highway_m = distance_m

    green_union = unary_union(green_geometries) if green_geometries else GeometryCollection()
    green_intersection = green_union.intersection(boundary_shape) if not green_union.is_empty else green_union
    green_area_m2 = green_intersection.area * 111320.0 * 111320.0 * math.cos(math.radians(centroid.y))

    return {
        "construction_count": construction_count,
        "major_highway_count": major_highway_count,
        "commercial_count": commercial_count,
        "walkway_count": walkway_count,
        "transit_count": transit_count,
        "nearest_construction_m": nearest_construction_m if nearest_construction_m is not None else 5000.0,
        "nearest_highway_m": nearest_highway_m if nearest_highway_m is not None else 5000.0,
        "boundary_area_sqkm": area_m2 / 1_000_000.0,
        "green_space_pct": max(0.0, min((green_area_m2 / area_m2) * 100.0, 100.0)),
    }

async def auto_generate_zones(db: AsyncSession, listings: list[PropertyListing]) -> int:
    """Create lifestyle zones only from verified boundary and OSM feature data."""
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

    verified_zones: list[LifestyleZone] = []

    for area_name, props in area_groups.items():
        if not props:
            continue

        prices = [p["price"] for p in props]
        num_props = len(props)
        avg_price = sum(prices) / num_props

        boundary_data = await get_boundary_polygon(area_name=area_name)
        if not boundary_data or not boundary_data.get("geojson"):
            logger.warning("Skipping zone '%s': verified boundary not available", area_name)
            continue

        boundary_shape = shape(boundary_data["geojson"])
        if isinstance(boundary_shape, Polygon):
            boundary_shape = MultiPolygon([boundary_shape])
        elif not isinstance(boundary_shape, MultiPolygon):
            logger.warning("Skipping zone '%s': unsupported boundary geometry", area_name)
            continue

        osm_metrics = await _fetch_zone_osm_metrics(area_name=area_name, boundary_data=boundary_data)
        if osm_metrics is None:
            logger.warning("Skipping zone '%s': verified OSM metrics unavailable", area_name)
            continue

        construction_count = int(osm_metrics["construction_count"])
        major_highway_count = int(osm_metrics["major_highway_count"])
        commercial_count = int(osm_metrics["commercial_count"])
        walkway_count = int(osm_metrics["walkway_count"])
        transit_count = int(osm_metrics["transit_count"])
        nearest_construction_m = float(osm_metrics["nearest_construction_m"])
        nearest_highway_m = float(osm_metrics["nearest_highway_m"])
        boundary_area_sqkm = float(osm_metrics["boundary_area_sqkm"])
        green_space = round(float(osm_metrics["green_space_pct"]), 1)

        construction_proximity = max(0.0, 1.0 - min(nearest_construction_m, 3000.0) / 3000.0)
        highway_proximity = max(0.0, 1.0 - min(nearest_highway_m, 3000.0) / 3000.0)

        construction_pressure = min(construction_count * 9.0, 36.0)
        highway_pressure = min(major_highway_count * 12.0, 48.0)
        proximity_pressure = construction_proximity * 18.0 + highway_proximity * 24.0

        noise = int(round(min(max(12.0 + construction_pressure + highway_pressure + proximity_pressure, 10.0), 95.0)))
        density = int(round(min(max((commercial_count / max(boundary_area_sqkm, 0.1)) * 6.0, 10.0), 95.0)))
        walkability = int(round(min(max(((walkway_count + transit_count * 3 + commercial_count * 2) / max(boundary_area_sqkm, 0.1)) * 2.5, 10.0), 95.0)))
        wkt = MultiPolygon(list(boundary_shape.geoms)).wkt

        zone = LifestyleZone(
            name=area_name,
            geometry=f"SRID=4326;{wkt}",
            density_score=density,
            noise_score=noise,
            walkability_score=walkability,
            green_space_pct=green_space,
            metadata_json={
                "verified_boundary": True,
                "boundary_source": "nominatim",
                "metrics_source": "openstreetmap_overpass",
                "property_count": num_props,
                "avg_price": round(avg_price, 0),
                "price_range": [min(prices), max(prices)],
                "osm_verified": {
                    "construction_count": construction_count,
                    "major_highway_count": major_highway_count,
                    "commercial_count": commercial_count,
                    "walkway_count": walkway_count,
                    "transit_count": transit_count,
                    "nearest_construction_m": round(nearest_construction_m, 1),
                    "nearest_highway_m": round(nearest_highway_m, 1),
                    "boundary_area_sqkm": round(boundary_area_sqkm, 3),
                    "green_space_pct": green_space,
                    "osm_type": boundary_data.get("osm_type"),
                    "osm_id": boundary_data.get("osm_id"),
                },
            },
        )
        verified_zones.append(zone)

        logger.info(
            "Generated zone '%s': %d props, avg price %.0f AED, "
            "density=%d, noise=%d, walk=%d, green=%.1f%%, construction=%d, highways=%d, commercial=%d",
            area_name, num_props, avg_price,
            density, noise, walkability, green_space,
            construction_count, major_highway_count, commercial_count,
        )

    if not verified_zones:
        logger.warning("No verified zones generated — keeping existing zones unchanged")
        return 0

    result = await db.execute(delete(LifestyleZone))
    await db.commit()
    logger.info("Cleared %d existing zones", result.rowcount)

    for zone in verified_zones:
        db.add(zone)

    await db.commit()
    logger.info("Auto-generated %d verified lifestyle zones from %d area groups", len(verified_zones), len(area_groups))
    return len(verified_zones)
