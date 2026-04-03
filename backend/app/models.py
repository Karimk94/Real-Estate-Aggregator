import datetime

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class PropertyListing(Base):
    __tablename__ = "property_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(256))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    bedrooms: Mapped[int] = mapped_column(Integer, nullable=False)
    bathrooms: Mapped[int] = mapped_column(Integer, nullable=False)
    area_sqft: Mapped[float] = mapped_column(Float, nullable=False)
    property_type: Mapped[str] = mapped_column(String(64), nullable=False)
    listing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    furnished: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    chiller_free: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    appliances_included: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    bills_included: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source: Mapped[str] = mapped_column(String(128), nullable=False, default="manual")
    location: Mapped[str] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=False
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        Index("idx_listings_location", "location", postgresql_using="gist"),
    )


class LifestyleZone(Base):
    __tablename__ = "lifestyle_zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(256), unique=True, nullable=False)
    geometry: Mapped[str] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326), nullable=False
    )
    density_score: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    noise_score: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    walkability_score: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    green_space_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    metadata_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        Index("idx_zones_geometry", "geometry", postgresql_using="gist"),
    )


class AreaHourlyScore(Base):
    __tablename__ = "area_hourly_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    dow: Mapped[int] = mapped_column(Integer, nullable=False)
    hour: Mapped[int] = mapped_column(Integer, nullable=False)
    crowd_score: Mapped[int] = mapped_column(Integer, nullable=False)
    noise_score: Mapped[int] = mapped_column(Integer, nullable=False)
    crowd_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    noise_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    source_mix: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="heuristic-v1")
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("idx_area_hourly_scores_lat_lng", "latitude", "longitude"),
        Index("idx_area_hourly_scores_dow_hour", "dow", "hour"),
        UniqueConstraint("latitude", "longitude", "dow", "hour", name="uq_area_hourly_scores_key"),
    )
