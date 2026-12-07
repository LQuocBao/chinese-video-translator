from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    clips,
    entries,
    exports,
    fusion,
    glossary,
    jobs,
    media,
    post_metadata,
    presets,
    projects,
    recognition,
    series,
    subtitles,
    system,
    tracks,
    translation,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(system.router)
api_v1_router.include_router(projects.router)
api_v1_router.include_router(media.router)
api_v1_router.include_router(jobs.router)
api_v1_router.include_router(recognition.router)
api_v1_router.include_router(subtitles.router)
api_v1_router.include_router(fusion.router)
api_v1_router.include_router(tracks.router)
api_v1_router.include_router(entries.router)
api_v1_router.include_router(glossary.router)
api_v1_router.include_router(translation.router)
api_v1_router.include_router(clips.router)
api_v1_router.include_router(presets.router)
api_v1_router.include_router(post_metadata.router)
api_v1_router.include_router(series.router)
api_v1_router.include_router(exports.router)
