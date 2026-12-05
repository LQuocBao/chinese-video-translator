from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.tracks import SubtitleTrackResponse
from app.services.subtitles import SubtitleImportService

router = APIRouter(tags=["subtitles"])


@router.post(
    "/projects/{project_id}/subtitles/import",
    response_model=SubtitleTrackResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_external_subtitle(
    project_id: uuid.UUID,
    file: UploadFile = File(...),
    episode_id: uuid.UUID | None = Query(default=None),
    language: str = Query(default="zh", max_length=16),
    label: str | None = Query(default=None, max_length=255),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SubtitleTrackResponse:
    raw = await file.read()
    track, _count, _enc = SubtitleImportService(db, settings).import_external_subtitle(
        project_id,
        filename=file.filename or "imported.srt",
        raw_bytes=raw,
        episode_id=episode_id,
        language=language,
        label=label,
    )
    return SubtitleTrackResponse.model_validate(track)
