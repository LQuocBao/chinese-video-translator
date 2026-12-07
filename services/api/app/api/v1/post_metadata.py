from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.publishing import (
    PostMetadataResponse,
    PostMetadataSuggestRequest,
    PostMetadataSuggestResponse,
    PostMetadataUpsert,
)
from app.services.post_metadata import PostMetadataService

router = APIRouter(tags=["post-metadata"])


@router.get("/projects/{project_id}/post-metadata", response_model=list[PostMetadataResponse])
def list_post_metadata(
    project_id: uuid.UUID,
    clip_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[PostMetadataResponse]:
    rows = PostMetadataService(db).list_metadata(project_id, clip_id=clip_id)
    return [PostMetadataResponse.model_validate(r) for r in rows]


@router.post("/projects/{project_id}/post-metadata", response_model=PostMetadataResponse)
def upsert_post_metadata(
    project_id: uuid.UUID,
    payload: PostMetadataUpsert,
    db: Session = Depends(get_db),
) -> PostMetadataResponse:
    row = PostMetadataService(db).upsert_metadata(project_id, payload)
    return PostMetadataResponse.model_validate(row)


@router.post(
    "/projects/{project_id}/post-metadata/suggest",
    response_model=PostMetadataSuggestResponse,
)
def suggest_post_metadata(
    project_id: uuid.UUID,
    payload: PostMetadataSuggestRequest,
    db: Session = Depends(get_db),
) -> PostMetadataSuggestResponse:
    return PostMetadataService(db).suggest_metadata(project_id, payload)
