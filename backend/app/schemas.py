import datetime

from pydantic import BaseModel, Field


class PropertyListingCreate(BaseModel):
    title: str = Field(..., max_length=256)
    description: str | None = None
    price: float = Field(..., gt=0)
    bedrooms: int = Field(..., ge=0)
    bathrooms: int = Field(..., ge=0)
    area_sqft: float = Field(..., gt=0)
    property_type: str = Field(..., max_length=64)
    listing_status: str = Field("active", max_length=32)
    furnished: bool = False
    chiller_free: bool = False
    appliances_included: bool = False
    bills_included: bool = False
    source: str = Field("manual", max_length=128)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class PropertyListingResponse(BaseModel):
    id: int
    title: str
    description: str | None
    price: float
    bedrooms: int
    bathrooms: int
    area_sqft: float
    property_type: str
    listing_status: str
    furnished: bool
    chiller_free: bool
    appliances_included: bool
    bills_included: bool
    source: str
    latitude: float
    longitude: float
    created_at: datetime.datetime

    model_config = {"from_attributes": True}


class LifestyleZoneCreate(BaseModel):
    name: str = Field(..., max_length=256)
    wkt: str
    density_score: int = Field(50, ge=0, le=100)
    noise_score: int = Field(50, ge=0, le=100)
    walkability_score: int = Field(50, ge=0, le=100)
    green_space_pct: float = Field(0.0, ge=0.0, le=100.0)
    metadata_json: dict | None = None


class LifestyleZoneResponse(BaseModel):
    id: int
    name: str
    density_score: int
    noise_score: int
    walkability_score: int
    green_space_pct: float
    metadata_json: dict | None
    created_at: datetime.datetime

    model_config = {"from_attributes": True}


class LifestyleZoneGeoResponse(BaseModel):
    id: int
    name: str
    density_score: int
    noise_score: int
    walkability_score: int
    green_space_pct: float
    metadata_json: dict | None
    geojson: dict


class PropertyFilterRequest(BaseModel):
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    radius_km: float | None = Field(None, gt=0, le=500)
    price_min: float | None = Field(None, ge=0)
    price_max: float | None = Field(None, ge=0)
    bedrooms: int | None = Field(None, ge=0)
    bathrooms: int | None = Field(None, ge=0)
    property_type: str | None = None
    furnished: bool | None = None
    chiller_free: bool | None = None
    appliances_included: bool | None = None
    bills_included: bool | None = None
    max_density: int | None = Field(None, ge=0, le=100)
    max_noise: int | None = Field(None, ge=0, le=100)
    min_walkability: int | None = Field(None, ge=0, le=100)
    min_green_space_pct: float | None = Field(None, ge=0.0, le=100.0)
    commute_polygon: dict | None = None
    limit: int = Field(50, ge=1, le=200)
    offset: int = Field(0, ge=0)


class FilteredPropertyResponse(BaseModel):
    listing: PropertyListingResponse
    zone_name: str | None = None
    zone_density: int | None = None
    zone_noise: int | None = None


class ScoreTimeContext(BaseModel):
    timezone: str
    dow: int
    hour: int


class ScoreValueResponse(BaseModel):
    crowd_score: int
    noise_score: int
    crowd_confidence: float
    noise_confidence: float


class ScoreBandsResponse(BaseModel):
    crowd_p10: int
    crowd_p90: int
    noise_p10: int
    noise_p90: int


class ScoreMetaResponse(BaseModel):
    model_version: str
    updated_at: datetime.datetime
    reliability_score: float | None = None
    source_mix: list[str]
    source_status: dict[str, str] | None = None
    source_values: dict[str, float] | None = None
    source_updated_at: dict[str, str] | None = None
    source_freshness_minutes: dict[str, int] | None = None
    zone_name: str | None = None
    data_points: int = 0


class PointRefResponse(BaseModel):
    latitude: float
    longitude: float


class PointScoreResponse(BaseModel):
    point: PointRefResponse
    time: ScoreTimeContext
    scores: ScoreValueResponse
    bands: ScoreBandsResponse
    meta: ScoreMetaResponse


class HourlyScoreBucket(BaseModel):
    hour: int
    crowd_score: int
    noise_score: int
    crowd_confidence: float
    noise_confidence: float


class HourlyProfileResponse(BaseModel):
    point: PointRefResponse
    timezone: str
    dow: int
    profile: list[HourlyScoreBucket]
    meta: ScoreMetaResponse


class ComparePointProfile(BaseModel):
    point: PointRefResponse
    zone_name: str | None = None
    peak_crowd_hour: int
    peak_noise_hour: int
    quietest_hour: int
    average_crowd: float
    average_noise: float


class CompareResponse(BaseModel):
    timezone: str
    dow: int
    points: list[ComparePointProfile]
