from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers.properties import router as properties_router

app = FastAPI(title="Real Estate Aggregator API", version="2.0.0")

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
