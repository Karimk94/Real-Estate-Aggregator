from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://postgres:postgres@db:5432/real_estate"
    backend_cors_origins: list[str] = ["http://localhost:3000"]
    google_maps_api_key: str = ""
    osm_overpass_url: str = "https://overpass-api.de/api/interpreter"
    rapidapi_key: str = ""
    rapidapi_host: str = "bayut14.p.rapidapi.com"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
