from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.publishing import ClipCreate, ClipResponse, ClipUpdate
from app.services.clips import ClipService

router = APIRouter(tags=["clips"])


@router.get("/projects/{project_id}/clips", response_model=list[ClipResponse])
def list_clips(
    project_id: uuid.UUID,
    episode_id: uuid.UUID | None = Query(default=None),
    review_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ClipResponse]:
    rows = ClipService(db).list_clips(
        project_id, episode_id=episode_id, review_status=review_status
    )
    return [ClipResponse.model_validate(r) for r in rows]


@router.post(
    "/projects/{project_id}/clips",
    response_model=ClipResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_clip(
    project_id: uuid.UUID,
    payload: ClipCreate,
    db: Session = Depends(get_db),
) -> ClipResponse:
    row = ClipService(db).create_clip(project_id, payload)
    return ClipResponse.model_validate(row)


@router.patch("/clips/{clip_id}", response_model=ClipResponse)
def update_clip(
    clip_id: uuid.UUID,
    payload: ClipUpdate,
    db: Session = Depends(get_db),
) -> ClipResponse:
    row = ClipService(db).update_clip(clip_id, payload)
    return ClipResponse.model_validate(row)


@router.delete("/clips/{clip_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clip(
    clip_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> Response:
    ClipService(db).delete_clip(clip_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
