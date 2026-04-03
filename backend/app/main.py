import logging
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete

from app.config import settings
from app.database import async_session
from app.ingestion.pipeline import auto_generate_zones, run_ingestion
from app.models import LifestyleZone, PropertyListing
from app.routers.properties import router as properties_router
from app.services.scoring import refresh_hotspot_profiles

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start app immediately; run ingestion/refresh jobs in background tasks."""

    stop_event = asyncio.Event()

    async def startup_ingestion() -> None:
        logger.info("Starting background ingestion from Bayut14 API...")
        try:
            async with async_session() as db:
                # Remove old records so each boot uses fresh live data only.
                result = await db.execute(delete(PropertyListing))
                zones_deleted = await db.execute(delete(LifestyleZone))
                await db.commit()
                logger.info("Cleared %d old listings (all sources)", result.rowcount)
                logger.info("Cleared %d old lifestyle zones", zones_deleted.rowcount)

                listings = await run_ingestion(db, count=180)
                logger.info("Auto-ingested %d live listings in background", len(listings))

                zones_count = await auto_generate_zones(db, listings)
                logger.info("Auto-generated %d lifestyle zones in background", zones_count)
        except Exception as e:
            logger.warning("Background ingestion failed: %s", e)

    async def hotspot_refresh_loop() -> None:
        while not stop_event.is_set():
            try:
                async with async_session() as db:
                    refreshed = await refresh_hotspot_profiles(db=db, timezone="Asia/Dubai")
                    if refreshed:
                        logger.info("Background refreshed %d hotspot profiles", refreshed)
            except Exception as e:
                logger.warning("Hotspot refresh loop error: %s", e)

            try:
                await asyncio.wait_for(stop_event.wait(), timeout=900)
            except asyncio.TimeoutError:
                continue

    ingestion_task = asyncio.create_task(startup_ingestion())
    refresh_task = asyncio.create_task(hotspot_refresh_loop())

    yield  # App runs here

    stop_event.set()
    ingestion_task.cancel()
    refresh_task.cancel()
    try:
        await ingestion_task
    except asyncio.CancelledError:
        pass
    try:
        await refresh_task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="Real Estate Aggregator API", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.backend_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(properties_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
