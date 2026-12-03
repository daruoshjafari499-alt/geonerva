from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routers import health, projects, ingestion, validation, mapping, preview_review, memory, gis, scientific_profile, target_intelligence, scientific_execution, canonical, laboratory

app = FastAPI(
    title="GeoNerva API",
    version="0.1.0",
    description="See docs/API.md and docs/ARCHITECTURE.md in the repo root.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(health.router)
app.include_router(projects.router)
app.include_router(ingestion.router)
app.include_router(validation.router)
app.include_router(mapping.router)
app.include_router(preview_review.router)
app.include_router(memory.router)
app.include_router(gis.router)
app.include_router(scientific_profile.router)
app.include_router(target_intelligence.router)
app.include_router(scientific_execution.router)
app.include_router(canonical.router)
app.include_router(laboratory.router)
