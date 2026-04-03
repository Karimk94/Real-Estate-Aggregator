import httpx

from app.config import settings


async def get_boundary_polygon(area_name: str, city: str = "Dubai") -> dict | None:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": f"{area_name}, {city}, United Arab Emirates",
                "format": "jsonv2",
                "limit": 1,
                "polygon_geojson": 1,
                "addressdetails": 1,
                "countrycodes": "ae",
            },
            headers={"User-Agent": "RealEstateAggregator/2.0"},
        )
        resp.raise_for_status()
        results = resp.json()

    if not results:
        return None

    match = results[0]
    osm_id = match.get("osm_id")
    osm_type = match.get("osm_type")
    if osm_id is None or osm_type not in {"relation", "way"}:
        return None

    area_id = int(osm_id) + (3600000000 if osm_type == "relation" else 2400000000)
    return {
        "name": match.get("display_name", area_name),
        "geojson": match.get("geojson"),
        "boundingbox": match.get("boundingbox"),
        "osm_id": int(osm_id),
        "osm_type": osm_type,
        "area_id": area_id,
    }


async def get_amenities_in_area(
    area_name: str, amenity_type: str = "restaurant", city: str = "Dubai"
) -> list[dict]:
    query = f"""
    [out:json][timeout:25];
    area["name"="{city}"]->.city;
    area["name"="{area_name}"](area.city)->.zone;
    node["amenity"="{amenity_type}"](area.zone);
    out body;
    """
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            settings.osm_overpass_url,
            data={"data": query},
        )
        resp.raise_for_status()
        data = resp.json()
        return [
            {
                "id": el["id"],
                "lat": el.get("lat"),
                "lon": el.get("lon"),
                "name": el.get("tags", {}).get("name"),
                "amenity": amenity_type,
            }
            for el in data.get("elements", [])
            if el.get("type") == "node"
        ]
