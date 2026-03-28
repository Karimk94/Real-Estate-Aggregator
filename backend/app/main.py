import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete

from app.config import settings
from app.database import async_session
from app.ingestion.pipeline import auto_generate_zones, run_ingestion
from app.models import PropertyListing
from app.routers.properties import router as properties_router

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """On startup: fetch live properties from Bayut14 API and auto-generate zones."""
    logger.info("Starting up — ingesting live properties from Bayut14 API...")
    try:
        async with async_session() as db:
            # Remove ALL old listings to start fresh with live data
            result = await db.execute(
                delete(PropertyListing)
            )
            await db.commit()
            logger.info("Cleared %d old listings (all sources)", result.rowcount)

            # Fetch fresh data
            listings = await run_ingestion(db, count=24)
            logger.info("Auto-ingested %d live listings on startup", len(listings))

            # Auto-generate lifestyle zones from property locations
            zones_count = await auto_generate_zones(db, listings)
            logger.info("Auto-generated %d lifestyle zones on startup", zones_count)
    except Exception as e:
        logger.warning("Startup ingestion failed (app will still start): %s", e)

    yield  # App runs here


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
