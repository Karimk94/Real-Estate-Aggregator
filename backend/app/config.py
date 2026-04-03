from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://postgres:postgres@db:5432/real_estate"
    backend_cors_origins: list[str] = ["http://localhost:3000"]
    google_maps_api_key: str = ""
    osm_overpass_url: str = "https://overpass-api.de/api/interpreter"
    osm_overpass_fallback_urls: str = "https://overpass.kumi.systems/api/interpreter,https://overpass.private.coffee/api/interpreter"
    osm_overpass_max_retries: int = 2
    osm_overpass_backoff_seconds: float = 1.2
    open_meteo_base_url: str = "https://api.open-meteo.com/v1/forecast"
    rapidapi_key: str = ""
    rapidapi_host: str = "bayut14.p.rapidapi.com"
    ingestion_sources: str = "bayut14"
    ingestion_purpose: str = "for-rent"
    ingestion_sort_orders: str = "latest,price_asc,price_desc"
    ingestion_max_pages: int = 8
    ingestion_google_reverse_geocode_limit: int = 25

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
