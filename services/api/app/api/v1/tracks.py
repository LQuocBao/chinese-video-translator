from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.models.entities import Project, SubtitleEntry, SubtitleTrack
from app.schemas.editor import (
    BulkEntryActionRequest,
    BulkOperationResponse,
    ShiftTrackRequest,
    SubtitleEntryCreateRequest,
    TrackUpdateRequest,
)
from app.schemas.tracks import (
    SubtitleEntryListResponse,
    SubtitleEntryResponse,
    SubtitleTrackListResponse,
    SubtitleTrackResponse,
)
from app.services.editor import EditorService

router = APIRouter(tags=["tracks"])


@router.get("/projects/{project_id}/tracks", response_model=SubtitleTrackListResponse)
def list_tracks(
    project_id: uuid.UUID,
    episode_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
) -> SubtitleTrackListResponse:
    if db.get(Project, project_id) is None:
        raise AppError(
            "NOT_FOUND",
            "Project not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    stmt = (
        select(SubtitleTrack)
        .where(SubtitleTrack.project_id == project_id)
        .order_by(SubtitleTrack.created_at.asc())
    )
    if episode_id is not None:
        stmt = stmt.where(SubtitleTrack.episode_id == episode_id)
    tracks = list(db.scalars(stmt).all())
    return SubtitleTrackListResponse(
        items=[SubtitleTrackResponse.model_validate(t) for t in tracks],
        total=len(tracks),
    )


@router.get("/tracks/{track_id}/entries", response_model=SubtitleEntryListResponse)
def list_track_entries(
    track_id: uuid.UUID,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> SubtitleEntryListResponse:
    if db.get(SubtitleTrack, track_id) is None:
        raise AppError(
            "NOT_FOUND",
            "Subtitle track not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    offset = 0
    if cursor is not None:
        try:
            offset = int(cursor)
            if offset < 0:
                raise ValueError
        except ValueError as exc:
            raise AppError(
                "VALIDATION_ERROR",
                "Invalid cursor parameter.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            ) from exc

    base_filter = (SubtitleEntry.track_id == track_id, SubtitleEntry.deleted_at.is_(None))
    total = int(db.scalar(select(func.count()).select_from(SubtitleEntry).where(*base_filter)) or 0)
    stmt = (
        select(SubtitleEntry)
        .where(*base_filter)
        .order_by(SubtitleEntry.start_ms.asc(), SubtitleEntry.order_index.asc())
        .offset(offset)
        .limit(limit)
    )
    entries = list(db.scalars(stmt).all())
    next_cursor = str(offset + limit) if (offset + len(entries)) < total else None
    return SubtitleEntryListResponse(
        items=[SubtitleEntryResponse.model_validate(e) for e in entries],
        next_cursor=next_cursor,
        total=total,
    )


@router.patch("/tracks/{track_id}", response_model=SubtitleTrackResponse)
def update_track(
    track_id: uuid.UUID,
    payload: TrackUpdateRequest,
    db: Session = Depends(get_db),
) -> SubtitleTrackResponse:
    track = EditorService(db).update_track(track_id, payload)
    return SubtitleTrackResponse.model_validate(track)


@router.post(
    "/tracks/{track_id}/entries",
    response_model=SubtitleEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_track_entry(
    track_id: uuid.UUID,
    payload: SubtitleEntryCreateRequest,
    db: Session = Depends(get_db),
) -> SubtitleEntryResponse:
    entry = EditorService(db).create_entry(track_id, payload)
    return SubtitleEntryResponse.model_validate(entry)


@router.post("/tracks/{track_id}/entries/bulk", response_model=BulkOperationResponse)
def bulk_update_entries(
    track_id: uuid.UUID,
    payload: BulkEntryActionRequest,
    db: Session = Depends(get_db),
) -> BulkOperationResponse:
    count = EditorService(db).bulk_update(track_id, payload)
    return BulkOperationResponse(updated_count=count)


@router.post("/tracks/{track_id}/entries/shift", response_model=BulkOperationResponse)
def shift_track_entries(
    track_id: uuid.UUID,
    payload: ShiftTrackRequest,
    db: Session = Depends(get_db),
) -> BulkOperationResponse:
    count = EditorService(db).shift_range(track_id, payload)
    return BulkOperationResponse(updated_count=count)
