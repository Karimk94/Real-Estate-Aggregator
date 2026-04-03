import datetime
from dataclasses import dataclass
from threading import Lock
from zoneinfo import ZoneInfo

from geoalchemy2.functions import ST_DWithin, ST_MakePoint, ST_SetSRID
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AreaHourlyScore, LifestyleZone, PropertyListing
from app.services.live_signals import LiveSignals, collect_live_signals


MODEL_VERSION = "heuristic-v1"
BASE_SOURCE_MIX = ["zones", "property_density", "temporal_pattern"]
PERSISTED_PROFILE_TTL_HOURS = 6
HOTSPOT_REFRESH_LIMIT = 10

_HOTSPOT_LOCK = Lock()
_HOTSPOT_COUNTS: dict[tuple[float, float], int] = {}
_REFRESH_STATS_LOCK = Lock()
_REFRESH_STATS: dict[str, float | int | str | None] = {
    "last_started_at": None,
    "last_completed_at": None,
    "last_duration_ms": None,
    "last_error": None,
    "last_refreshed_count": 0,
    "total_refresh_runs": 0,
    "total_refreshed_points": 0,
}


def _bump_hotspot(latitude: float, longitude: float) -> None:
    key = _rounded_coords(latitude, longitude)
    with _HOTSPOT_LOCK:
        _HOTSPOT_COUNTS[key] = _HOTSPOT_COUNTS.get(key, 0) + 1


def get_hotspots(limit: int = HOTSPOT_REFRESH_LIMIT) -> list[tuple[float, float]]:
    with _HOTSPOT_LOCK:
        ranked = sorted(_HOTSPOT_COUNTS.items(), key=lambda item: item[1], reverse=True)
    return [coords for coords, _count in ranked[:limit]]


def get_hotspot_stats(limit: int = HOTSPOT_REFRESH_LIMIT) -> dict:
    with _HOTSPOT_LOCK:
        ranked = sorted(_HOTSPOT_COUNTS.items(), key=lambda item: item[1], reverse=True)

    top_points = [
        {
            "latitude": coords[0],
            "longitude": coords[1],
            "hits": count,
        }
        for coords, count in ranked[:limit]
    ]

    with _REFRESH_STATS_LOCK:
        stats_copy = dict(_REFRESH_STATS)

    return {
        "tracked_points": len(ranked),
        "top_points": top_points,
        "refresh_stats": stats_copy,
    }


def _compute_reliability_score(source_status: dict[str, str] | None, source_freshness: dict[str, int] | None) -> float:
    if not source_status:
        return 0.45

    score = 0.45
    for status in source_status.values():
        if status == "live":
            score += 0.2
        elif status == "rate_limited":
            score += 0.06
        elif status == "fallback":
            score -= 0.08

    if source_freshness:
        avg_freshness = sum(source_freshness.values()) / max(len(source_freshness), 1)
        if avg_freshness <= 5:
            score += 0.12
        elif avg_freshness <= 30:
            score += 0.06
        elif avg_freshness <= 90:
            score -= 0.03
        else:
            score -= 0.1

    return max(0.1, min(0.99, round(score, 3)))


def _rounded_coords(latitude: float, longitude: float) -> tuple[float, float]:
    return round(latitude, 4), round(longitude, 4)


async def _read_persisted_profile(
    db: AsyncSession,
    latitude: float,
    longitude: float,
    dow: int,
) -> tuple[list[dict], dict | None]:
    lat_r, lng_r = _rounded_coords(latitude, longitude)
    stmt = (
        select(AreaHourlyScore)
        .where(
            AreaHourlyScore.latitude == lat_r,
            AreaHourlyScore.longitude == lng_r,
            AreaHourlyScore.dow == dow,
        )
        .order_by(AreaHourlyScore.hour.asc())
    )
    result = await db.execute(stmt)
    rows = list(result.scalars().all())
    if len(rows) != 24:
        return [], None

    updated_at = rows[0].updated_at
    if not updated_at:
        return [], None

    age_hours = (datetime.datetime.now(datetime.timezone.utc) - updated_at).total_seconds() / 3600
    if age_hours > PERSISTED_PROFILE_TTL_HOURS:
        return [], None

    source_blob = rows[0].source_mix or {}
    profile = [
        {
            "hour": r.hour,
            "crowd_score": r.crowd_score,
            "noise_score": r.noise_score,
            "crowd_confidence": r.crowd_confidence,
            "noise_confidence": r.noise_confidence,
        }
        for r in rows
    ]

    meta = {
        "model_version": rows[0].model_version,
        "updated_at": updated_at,
        "source_mix": source_blob.get("mix", BASE_SOURCE_MIX),
        "source_status": source_blob.get("status"),
        "source_values": source_blob.get("values"),
        "source_updated_at": source_blob.get("updated_at"),
        "source_freshness_minutes": source_blob.get("freshness_minutes"),
        "reliability_score": _compute_reliability_score(
            source_blob.get("status"),
            source_blob.get("freshness_minutes"),
        ),
    }
    return profile, meta


async def _persist_profile(
    db: AsyncSession,
    latitude: float,
    longitude: float,
    dow: int,
    profile: list[dict],
    source_blob: dict,
) -> None:
    lat_r, lng_r = _rounded_coords(latitude, longitude)
    existing_stmt = select(AreaHourlyScore).where(
        AreaHourlyScore.latitude == lat_r,
        AreaHourlyScore.longitude == lng_r,
        AreaHourlyScore.dow == dow,
    )
    existing_result = await db.execute(existing_stmt)
    for row in existing_result.scalars().all():
        await db.delete(row)

    for bucket in profile:
        db.add(
            AreaHourlyScore(
                latitude=lat_r,
                longitude=lng_r,
                dow=dow,
                hour=bucket["hour"],
                crowd_score=bucket["crowd_score"],
                noise_score=bucket["noise_score"],
                crowd_confidence=bucket["crowd_confidence"],
                noise_confidence=bucket["noise_confidence"],
                source_mix=source_blob,
                model_version=MODEL_VERSION,
            )
        )
    await db.commit()


@dataclass
class ScoreContext:
    zone_name: str | None
    base_density: int
    base_noise: int
    nearby_listings: int
    confidence_boost: float


def _clamp_score(value: float) -> int:
    return max(0, min(100, int(round(value))))


def _clamp_confidence(value: float) -> float:
    return max(0.35, min(0.98, round(value, 3)))


async def _resolve_context(db: AsyncSession, latitude: float, longitude: float) -> ScoreContext:
    point = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)

    zone_stmt = (
        select(
            LifestyleZone.name,
            LifestyleZone.density_score,
            LifestyleZone.noise_score,
        )
        .where(func.ST_Intersects(point, LifestyleZone.geometry))
        .limit(1)
    )
    zone_result = await db.execute(zone_stmt)
    zone = zone_result.first()

    if zone:
        zone_name = zone.name
        base_density = int(zone.density_score)
        base_noise = int(zone.noise_score)
        confidence_boost = 0.25
    else:
        nearest_stmt = (
            select(
                LifestyleZone.name,
                LifestyleZone.density_score,
                LifestyleZone.noise_score,
            )
            .order_by(func.ST_DistanceSphere(point, func.ST_Centroid(LifestyleZone.geometry)))
            .limit(1)
        )
        nearest_result = await db.execute(nearest_stmt)
        nearest = nearest_result.first()
        if nearest:
            zone_name = f"Near {nearest.name}"
            base_density = int(nearest.density_score)
            base_noise = int(nearest.noise_score)
            confidence_boost = 0.12
        else:
            zone_name = None
            base_density = 50
            base_noise = 50
            confidence_boost = 0.0

    nearby_stmt = select(func.count(PropertyListing.id)).where(
        ST_DWithin(PropertyListing.location, point, 1200, use_spheroid=True)
    )
    nearby_count_result = await db.execute(nearby_stmt)
    nearby_listings = int(nearby_count_result.scalar() or 0)

    return ScoreContext(
        zone_name=zone_name,
        base_density=base_density,
        base_noise=base_noise,
        nearby_listings=nearby_listings,
        confidence_boost=confidence_boost,
    )


def _hour_adjustments(hour: int, dow: int) -> tuple[float, float]:
    weekday = dow < 5
    commute_spike = 14 if weekday and (7 <= hour <= 9 or 17 <= hour <= 19) else 0
    lunch_spike = 7 if 12 <= hour <= 14 else 0
    nightlife_spike = 12 if hour >= 21 or hour <= 1 else 0
    late_night_drop = -8 if 2 <= hour <= 5 else 0
    weekend_shift = 6 if not weekday and 14 <= hour <= 22 else 0

    crowd_adjust = commute_spike + lunch_spike + weekend_shift + nightlife_spike + late_night_drop
    noise_adjust = (commute_spike * 0.8) + (lunch_spike * 0.5) + weekend_shift + (nightlife_spike * 1.25) + (late_night_drop * 0.3)
    return crowd_adjust, noise_adjust


def _hour_activity_multiplier(hour: int, dow: int) -> float:
    weekday = dow < 5
    if weekday and (7 <= hour <= 9 or 17 <= hour <= 19):
        return 1.0
    if 12 <= hour <= 14:
        return 0.75
    if hour >= 21 or hour <= 1:
        return 0.85
    if 2 <= hour <= 5:
        return 0.35
    if not weekday and 14 <= hour <= 22:
        return 0.9
    return 0.55


def _compute_bucket(context: ScoreContext, live: LiveSignals, hour: int, dow: int) -> dict:
    crowd_adjust, noise_adjust = _hour_adjustments(hour, dow)

    listing_density_lift = min(12, context.nearby_listings * 0.8)
    live_activity_lift = (live.activity_index / 100.0) * 18.0 * _hour_activity_multiplier(hour, dow)
    live_traffic_lift = (live.traffic_index / 100.0) * 14.0 * _hour_activity_multiplier(hour, dow)
    weather_noise_lift = live.weather_noise_by_hour.get(hour, 0.0)

    crowd_score = _clamp_score(context.base_density + crowd_adjust + listing_density_lift + live_activity_lift)
    noise_score = _clamp_score(
        context.base_noise + noise_adjust + (listing_density_lift * 0.6) + live_traffic_lift + weather_noise_lift
    )

    base_confidence = 0.52 + context.confidence_boost
    listing_confidence = min(0.22, context.nearby_listings * 0.012)
    live_signal_confidence = 0.08 if "heuristic_only" not in live.source_mix else 0.0
    diurnal_confidence = 0.03 if 6 <= hour <= 22 else -0.02

    crowd_confidence = _clamp_confidence(
        base_confidence + listing_confidence + diurnal_confidence + live_signal_confidence
    )
    noise_confidence = _clamp_confidence(
        base_confidence + (listing_confidence * 0.8) + diurnal_confidence + live_signal_confidence
    )

    return {
        "hour": hour,
        "crowd_score": crowd_score,
        "noise_score": noise_score,
        "crowd_confidence": crowd_confidence,
        "noise_confidence": noise_confidence,
    }


def _to_time_bucket(timestamp: datetime.datetime | None, timezone: str | None) -> tuple[datetime.datetime, str]:
    tz_name = timezone or "Asia/Dubai"
    zone = ZoneInfo(tz_name)
    if timestamp is None:
        ts = datetime.datetime.now(tz=zone)
    else:
        ts = timestamp.astimezone(zone) if timestamp.tzinfo else timestamp.replace(tzinfo=zone)
    return ts, tz_name


async def compute_hourly_profile(
    db: AsyncSession,
    latitude: float,
    longitude: float,
    dow: int | None,
    timezone: str | None,
    force_refresh: bool = False,
) -> dict:
    ts, tz_name = _to_time_bucket(None, timezone)
    resolved_dow = int(dow if dow is not None else ts.weekday())
    context = await _resolve_context(db, latitude, longitude)

    _bump_hotspot(latitude, longitude)

    if not force_refresh:
        persisted_profile, persisted_meta = await _read_persisted_profile(
            db=db,
            latitude=latitude,
            longitude=longitude,
            dow=resolved_dow,
        )
        if persisted_profile and persisted_meta:
            return {
                "point": {"latitude": latitude, "longitude": longitude},
                "timezone": tz_name,
                "dow": resolved_dow,
                "profile": persisted_profile,
                "meta": {
                    **persisted_meta,
                    "zone_name": context.zone_name,
                    "data_points": context.nearby_listings,
                },
            }

    live = await collect_live_signals(latitude=latitude, longitude=longitude, timezone=tz_name)

    profile = [_compute_bucket(context, live, hour, resolved_dow) for hour in range(24)]
    source_blob = {
        "mix": BASE_SOURCE_MIX + live.source_mix,
        "status": live.source_status,
        "values": live.source_values,
        "updated_at": live.source_updated_at,
        "freshness_minutes": live.source_freshness_minutes,
    }
    await _persist_profile(
        db=db,
        latitude=latitude,
        longitude=longitude,
        dow=resolved_dow,
        profile=profile,
        source_blob=source_blob,
    )

    return {
        "point": {"latitude": latitude, "longitude": longitude},
        "timezone": tz_name,
        "dow": resolved_dow,
        "profile": profile,
        "meta": {
            "model_version": MODEL_VERSION,
            "updated_at": datetime.datetime.now(datetime.timezone.utc),
            "source_mix": BASE_SOURCE_MIX + live.source_mix,
            "source_status": live.source_status,
            "source_values": live.source_values,
            "source_updated_at": live.source_updated_at,
            "source_freshness_minutes": live.source_freshness_minutes,
            "reliability_score": _compute_reliability_score(
                live.source_status,
                live.source_freshness_minutes,
            ),
            "zone_name": context.zone_name,
            "data_points": context.nearby_listings,
        },
    }


async def compute_point_score(
    db: AsyncSession,
    latitude: float,
    longitude: float,
    timestamp: datetime.datetime | None,
    timezone: str | None,
) -> dict:
    ts, tz_name = _to_time_bucket(timestamp, timezone)
    _bump_hotspot(latitude, longitude)
    context = await _resolve_context(db, latitude, longitude)
    live = await collect_live_signals(latitude=latitude, longitude=longitude, timezone=tz_name)
    bucket = _compute_bucket(context, live, ts.hour, ts.weekday())

    crowd_margin = max(4, int(round((1 - bucket["crowd_confidence"]) * 22)))
    noise_margin = max(4, int(round((1 - bucket["noise_confidence"]) * 22)))

    return {
        "point": {"latitude": latitude, "longitude": longitude},
        "time": {
            "timezone": tz_name,
            "dow": ts.weekday(),
            "hour": ts.hour,
        },
        "scores": {
            "crowd_score": bucket["crowd_score"],
            "noise_score": bucket["noise_score"],
            "crowd_confidence": bucket["crowd_confidence"],
            "noise_confidence": bucket["noise_confidence"],
        },
        "bands": {
            "crowd_p10": _clamp_score(bucket["crowd_score"] - crowd_margin),
            "crowd_p90": _clamp_score(bucket["crowd_score"] + crowd_margin),
            "noise_p10": _clamp_score(bucket["noise_score"] - noise_margin),
            "noise_p90": _clamp_score(bucket["noise_score"] + noise_margin),
        },
        "meta": {
            "model_version": MODEL_VERSION,
            "updated_at": datetime.datetime.now(datetime.timezone.utc),
            "source_mix": BASE_SOURCE_MIX + live.source_mix,
            "source_status": live.source_status,
            "source_values": live.source_values,
            "source_updated_at": live.source_updated_at,
            "source_freshness_minutes": live.source_freshness_minutes,
            "reliability_score": _compute_reliability_score(
                live.source_status,
                live.source_freshness_minutes,
            ),
            "zone_name": context.zone_name,
            "data_points": context.nearby_listings,
        },
    }


async def refresh_hotspot_profiles(
    db: AsyncSession,
    timezone: str | None = None,
) -> int:
    started = datetime.datetime.now(datetime.timezone.utc)
    with _REFRESH_STATS_LOCK:
        _REFRESH_STATS["last_started_at"] = started.isoformat()
        _REFRESH_STATS["last_error"] = None

    points = get_hotspots(limit=HOTSPOT_REFRESH_LIMIT)
    if not points:
        finished = datetime.datetime.now(datetime.timezone.utc)
        duration_ms = int((finished - started).total_seconds() * 1000)
        with _REFRESH_STATS_LOCK:
            _REFRESH_STATS["last_completed_at"] = finished.isoformat()
            _REFRESH_STATS["last_duration_ms"] = duration_ms
            _REFRESH_STATS["last_refreshed_count"] = 0
            _REFRESH_STATS["total_refresh_runs"] = int(_REFRESH_STATS["total_refresh_runs"] or 0) + 1
        return 0

    ts, _tz_name = _to_time_bucket(None, timezone)
    dow = ts.weekday()
    refreshed = 0
    try:
        for latitude, longitude in points:
            await compute_hourly_profile(
                db=db,
                latitude=latitude,
                longitude=longitude,
                dow=dow,
                timezone=timezone,
                force_refresh=True,
            )
            refreshed += 1
    except Exception as exc:
        with _REFRESH_STATS_LOCK:
            _REFRESH_STATS["last_error"] = str(exc)
        raise
    finally:
        finished = datetime.datetime.now(datetime.timezone.utc)
        duration_ms = int((finished - started).total_seconds() * 1000)
        with _REFRESH_STATS_LOCK:
            _REFRESH_STATS["last_completed_at"] = finished.isoformat()
            _REFRESH_STATS["last_duration_ms"] = duration_ms
            _REFRESH_STATS["last_refreshed_count"] = refreshed
            _REFRESH_STATS["total_refresh_runs"] = int(_REFRESH_STATS["total_refresh_runs"] or 0) + 1
            _REFRESH_STATS["total_refreshed_points"] = int(_REFRESH_STATS["total_refreshed_points"] or 0) + refreshed

    return refreshed


async def compute_compare(
    db: AsyncSession,
    points: list[tuple[float, float]],
    dow: int | None,
    timezone: str | None,
) -> dict:
    ts, tz_name = _to_time_bucket(None, timezone)
    resolved_dow = int(dow if dow is not None else ts.weekday())

    result_points = []
    for latitude, longitude in points[:5]:
        profile_payload = await compute_hourly_profile(
            db=db,
            latitude=latitude,
            longitude=longitude,
            dow=resolved_dow,
            timezone=tz_name,
        )
        profile = profile_payload["profile"]
        peak_crowd = max(profile, key=lambda b: b["crowd_score"])
        peak_noise = max(profile, key=lambda b: b["noise_score"])
        quietest = min(profile, key=lambda b: (b["crowd_score"] + b["noise_score"]))

        avg_crowd = round(sum(b["crowd_score"] for b in profile) / 24, 1)
        avg_noise = round(sum(b["noise_score"] for b in profile) / 24, 1)

        result_points.append(
            {
                "point": {"latitude": latitude, "longitude": longitude},
                "zone_name": profile_payload["meta"]["zone_name"],
                "peak_crowd_hour": peak_crowd["hour"],
                "peak_noise_hour": peak_noise["hour"],
                "quietest_hour": quietest["hour"],
                "average_crowd": avg_crowd,
                "average_noise": avg_noise,
            }
        )

    return {
        "timezone": tz_name,
        "dow": resolved_dow,
        "points": result_points,
    }
