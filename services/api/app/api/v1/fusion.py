from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.ocr_fusion import (
    FusionMatchListResponse,
    FusionMatchResponse,
    FusionMatchUpdateRequest,
    FusionRunRequest,
)
from app.services.fusion import FusionService

router = APIRouter(tags=["fusion"])


@router.post("/projects/{project_id}/fusion", response_model=FusionMatchListResponse)
def run_fusion(
    project_id: uuid.UUID,
    payload: FusionRunRequest | None = None,
    db: Session = Depends(get_db),
) -> FusionMatchListResponse:
    req = payload or FusionRunRequest()
    matches = FusionService(db).run_fusion(project_id, req)
    return FusionMatchListResponse(
        items=[FusionMatchResponse.model_validate(m) for m in matches],
        total=len(matches),
    )


@router.get("/projects/{project_id}/fusion-matches", response_model=FusionMatchListResponse)
def list_fusion_matches(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> FusionMatchListResponse:
    matches = FusionService(db).list_matches(project_id)
    return FusionMatchListResponse(
        items=[FusionMatchResponse.model_validate(m) for m in matches],
        total=len(matches),
    )


@router.patch("/fusion-matches/{match_id}", response_model=FusionMatchResponse)
def review_fusion_match(
    match_id: uuid.UUID,
    payload: FusionMatchUpdateRequest,
    db: Session = Depends(get_db),
) -> FusionMatchResponse:
    match = FusionService(db).review_match(match_id, payload)
    return FusionMatchResponse.model_validate(match)
