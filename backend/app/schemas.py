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
    max_density: int | None = Field(None, ge=0, le=100)
    max_noise: int | None = Field(None, ge=0, le=100)
    min_walkability: int | None = Field(None, ge=0, le=100)
    min_green_space_pct: float | None = Field(None, ge=0.0, le=100.0)
    limit: int = Field(50, ge=1, le=200)
    offset: int = Field(0, ge=0)


class FilteredPropertyResponse(BaseModel):
    listing: PropertyListingResponse
    zone_name: str | None = None
    zone_density: int | None = None
    zone_noise: int | None = None
