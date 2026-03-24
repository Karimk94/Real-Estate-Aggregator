import httpx

from app.config import settings


async def get_boundary_polygon(area_name: str, city: str = "Dubai") -> dict | None:
    query = f"""
    [out:json][timeout:25];
    area["name"="{city}"]->.city;
    (
      relation["name"="{area_name}"]["boundary"="administrative"](area.city);
      relation["name"="{area_name}"]["landuse"](area.city);
      way["name"="{area_name}"]["boundary"="administrative"](area.city);
    );
    out body;
    >;
    out skel qt;
    """
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            settings.osm_overpass_url,
            data={"data": query},
        )
        resp.raise_for_status()
        return resp.json()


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
