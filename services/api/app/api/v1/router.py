from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import jobs, media, projects, recognition, system, tracks

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(system.router)
api_v1_router.include_router(projects.router)
api_v1_router.include_router(media.router)
api_v1_router.include_router(jobs.router)
api_v1_router.include_router(recognition.router)
api_v1_router.include_router(tracks.router)
