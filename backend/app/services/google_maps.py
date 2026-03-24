import httpx

from app.config import settings

BASE_URL = "https://maps.googleapis.com/maps/api"


async def reverse_geocode(lat: float, lng: float) -> str | None:
    if not settings.google_maps_api_key:
        return None
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"{BASE_URL}/geocode/json",
            params={"latlng": f"{lat},{lng}", "key": settings.google_maps_api_key},
        )
        resp.raise_for_status()
        data = resp.json()
        results = data.get("results", [])
        if results:
            return results[0].get("formatted_address")
    return None


async def nearby_places(
    lat: float, lng: float, radius: int = 1000, place_type: str = "restaurant"
) -> list[dict]:
    if not settings.google_maps_api_key:
        return []
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"{BASE_URL}/place/nearbysearch/json",
            params={
                "location": f"{lat},{lng}",
                "radius": radius,
                "type": place_type,
                "key": settings.google_maps_api_key,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return [
            {
                "name": p.get("name"),
                "lat": p["geometry"]["location"]["lat"],
                "lng": p["geometry"]["location"]["lng"],
                "types": p.get("types", []),
                "rating": p.get("rating"),
            }
            for p in data.get("results", [])
        ]
