import datetime
from dataclasses import dataclass
from threading import Lock
from zoneinfo import ZoneInfo

import httpx

from app.config import settings


@dataclass
class LiveSignals:
    traffic_index: float
    activity_index: float
    weather_noise_by_hour: dict[int, float]
    source_mix: list[str]
    source_status: dict[str, str]
    source_values: dict[str, float]
    source_updated_at: dict[str, str]
    source_freshness_minutes: dict[str, int]


_CACHE_LOCK = Lock()
_SIGNAL_CACHE: dict[str, tuple[datetime.datetime, LiveSignals]] = {}
_LAST_CALL_AT: dict[str, datetime.datetime] = {}
_SOURCE_MIN_INTERVAL_SECONDS = {
    "open_meteo_weather": 3,
    "osm_overpass_activity": 5,
}
_CACHE_TTL_SECONDS = 15 * 60


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


async def _fetch_weather_hourly_noise_adjustments(
    latitude: float,
    longitude: float,
    timezone: str,
) -> tuple[dict[int, float], str, dict[str, float]]:
    url = settings.open_meteo_base_url
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "wind_speed_10m,precipitation_probability",
        "forecast_days": 1,
        "timezone": timezone,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        data = response.json()

    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    wind = hourly.get("wind_speed_10m", [])
    rain_prob = hourly.get("precipitation_probability", [])

    by_hour: dict[int, float] = {}
    collected_wind = []
    collected_rain = []

    for ts, wind_val, rain_val in zip(times, wind, rain_prob):
        try:
            dt = datetime.datetime.fromisoformat(ts)
        except ValueError:
            continue

        wind_f = float(wind_val or 0.0)
        rain_f = float(rain_val or 0.0)
        # Wind and rain usually increase perceived ambient noise.
        noise_delta = _clamp((wind_f / 7.0) + (rain_f / 20.0), 0.0, 10.0)
        by_hour[dt.hour] = noise_delta
        collected_wind.append(wind_f)
        collected_rain.append(rain_f)

    avg_wind = (sum(collected_wind) / len(collected_wind)) if collected_wind else 0.0
    avg_rain_prob = (sum(collected_rain) / len(collected_rain)) if collected_rain else 0.0

    return by_hour, "live", {
        "avg_wind_kmh": round(avg_wind, 2),
        "avg_precip_probability": round(avg_rain_prob, 2),
    }


async def _fetch_osm_point_activity(latitude: float, longitude: float) -> tuple[float, float, str, dict[str, float]]:
    query = f"""
    [out:json][timeout:25];
    (
      node[\"amenity\"~\"restaurant|cafe|bar|pub|nightclub|fast_food\"](around:1200,{latitude},{longitude});
      node[\"highway\"=\"bus_stop\"](around:1200,{latitude},{longitude});
      way[\"highway\"~\"motorway|trunk|primary|secondary\"](around:1800,{latitude},{longitude});
    );
    out body qt;
    """

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(settings.osm_overpass_url, data={"data": query})
        response.raise_for_status()
        data = response.json()

    venues = 0
    transit_stops = 0
    major_roads = 0

    for element in data.get("elements", []):
        tags = element.get("tags") or {}
        amenity = tags.get("amenity")
        highway = tags.get("highway")

        if amenity in {"restaurant", "cafe", "bar", "pub", "nightclub", "fast_food"}:
            venues += 1
        if highway == "bus_stop":
            transit_stops += 1
        if highway in {"motorway", "trunk", "primary", "secondary"}:
            major_roads += 1

    # Normalize to 0-100 with conservative caps.
    traffic_index = _clamp((major_roads * 9.0) + (transit_stops * 2.0), 0.0, 100.0)
    activity_index = _clamp((venues * 2.2) + (transit_stops * 1.6), 0.0, 100.0)

    return traffic_index, activity_index, "live", {
        "venues": float(venues),
        "transit_stops": float(transit_stops),
        "major_roads": float(major_roads),
    }


async def collect_live_signals(
    latitude: float,
    longitude: float,
    timezone: str | None,
) -> LiveSignals:
    tz_name = timezone or "Asia/Dubai"
    try:
        ZoneInfo(tz_name)
    except Exception:
        tz_name = "Asia/Dubai"

    source_mix: list[str] = []
    source_status: dict[str, str] = {}
    source_values: dict[str, float] = {}
    source_updated_at: dict[str, str] = {}
    source_freshness_minutes: dict[str, int] = {}

    weather_noise_by_hour = {h: 0.0 for h in range(24)}
    traffic_index = 45.0
    activity_index = 45.0
    now_utc = datetime.datetime.now(datetime.timezone.utc)

    lat_key = round(latitude, 3)
    lng_key = round(longitude, 3)
    cache_key = f"{lat_key}:{lng_key}:{tz_name}"

    with _CACHE_LOCK:
        cached = _SIGNAL_CACHE.get(cache_key)
    if cached:
        cached_at, cached_payload = cached
        cache_age_seconds = (now_utc - cached_at).total_seconds()
        if cache_age_seconds <= _CACHE_TTL_SECONDS:
            return cached_payload

    def can_call_source(source_name: str) -> bool:
        min_interval = _SOURCE_MIN_INTERVAL_SECONDS.get(source_name, 1)
        with _CACHE_LOCK:
            last = _LAST_CALL_AT.get(source_name)
            if not last:
                _LAST_CALL_AT[source_name] = now_utc
                return True
            if (now_utc - last).total_seconds() >= min_interval:
                _LAST_CALL_AT[source_name] = now_utc
                return True
            return False

    try:
        if can_call_source("open_meteo_weather"):
            weather_noise_by_hour, weather_status, weather_values = await _fetch_weather_hourly_noise_adjustments(
                latitude=latitude,
                longitude=longitude,
                timezone=tz_name,
            )
            source_mix.append("open_meteo_weather")
            source_status["open_meteo_weather"] = weather_status
            source_values.update(weather_values)
            source_updated_at["open_meteo_weather"] = now_utc.isoformat()
            source_freshness_minutes["open_meteo_weather"] = 0
        else:
            source_status["open_meteo_weather"] = "rate_limited"
            source_freshness_minutes["open_meteo_weather"] = 15
    except Exception:
        source_status["open_meteo_weather"] = "fallback"
        source_freshness_minutes["open_meteo_weather"] = 60

    try:
        if can_call_source("osm_overpass_activity"):
            traffic_index, activity_index, osm_status, osm_values = await _fetch_osm_point_activity(
                latitude=latitude,
                longitude=longitude,
            )
            source_mix.append("osm_overpass_activity")
            source_status["osm_overpass_activity"] = osm_status
            source_values.update(osm_values)
            source_updated_at["osm_overpass_activity"] = now_utc.isoformat()
            source_freshness_minutes["osm_overpass_activity"] = 0
        else:
            source_status["osm_overpass_activity"] = "rate_limited"
            source_freshness_minutes["osm_overpass_activity"] = 20
    except Exception:
        source_status["osm_overpass_activity"] = "fallback"
        source_freshness_minutes["osm_overpass_activity"] = 90

    if not source_mix:
        source_mix = ["heuristic_only"]

    source_values["traffic_index"] = round(traffic_index, 2)
    source_values["activity_index"] = round(activity_index, 2)

    payload = LiveSignals(
        traffic_index=traffic_index,
        activity_index=activity_index,
        weather_noise_by_hour=weather_noise_by_hour,
        source_mix=source_mix,
        source_status=source_status,
        source_values=source_values,
        source_updated_at=source_updated_at,
        source_freshness_minutes=source_freshness_minutes,
    )

    with _CACHE_LOCK:
        _SIGNAL_CACHE[cache_key] = (now_utc, payload)

    return payload
