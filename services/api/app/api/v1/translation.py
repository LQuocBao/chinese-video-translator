from __future__ import annotations

import uuid
from dataclasses import asdict

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models.entities import SubtitleEntryVersion, TranslationRun
from app.schemas.translation import (
    ProviderHealthItem,
    QAFlagSummaryResponse,
    RetranslateEntryRequest,
    SubtitleEntryVersionListResponse,
    SubtitleEntryVersionResponse,
    TranslateTrackRequest,
    TranslationEstimateRequest,
    TranslationEstimateResponse,
    TranslationRunListResponse,
    TranslationRunResponse,
    TranslationSettingsResponse,
)
from app.services.translation import TranslationService, list_provider_health

router = APIRouter(tags=["translation"])


@router.get("/settings/translation", response_model=TranslationSettingsResponse)
def get_translation_settings(
    settings: Settings = Depends(get_settings),
) -> TranslationSettingsResponse:
    providers = [ProviderHealthItem(**asdict(p)) for p in list_provider_health(settings)]
    return TranslationSettingsResponse(
        default_provider=settings.translation_provider_default or "gemini",
        providers=providers,
    )


@router.post(
    "/projects/{project_id}/translation/estimate",
    response_model=TranslationEstimateResponse,
)
def estimate_translation_cost(
    project_id: uuid.UUID,
    payload: TranslationEstimateRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TranslationEstimateResponse:
    req = payload or TranslationEstimateRequest()
    return TranslationService(db, settings).estimate_cost(project_id, req)


@router.post("/tracks/{track_id}/translate", response_model=TranslationRunResponse)
def translate_track(
    track_id: uuid.UUID,
    payload: TranslateTrackRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TranslationRunResponse:
    req = payload or TranslateTrackRequest()
    run = TranslationService(db, settings).translate_track(track_id, req)
    return TranslationRunResponse.model_validate(run)


@router.post("/entries/{entry_id}/retranslate", response_model=TranslationRunResponse)
def retranslate_entry(
    entry_id: uuid.UUID,
    payload: RetranslateEntryRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TranslationRunResponse:
    req = payload or RetranslateEntryRequest()
    run = TranslationService(db, settings).retranslate_entry(entry_id, req)
    return TranslationRunResponse.model_validate(run)


@router.get("/entries/{entry_id}/versions", response_model=SubtitleEntryVersionListResponse)
def get_entry_versions(
    entry_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> SubtitleEntryVersionListResponse:
    versions = list(
        db.scalars(
            select(SubtitleEntryVersion)
            .where(SubtitleEntryVersion.subtitle_entry_id == entry_id)
            .order_by(SubtitleEntryVersion.version_number.desc())
        ).all()
    )
    return SubtitleEntryVersionListResponse(
        items=[SubtitleEntryVersionResponse.model_validate(v) for v in versions],
        total=len(versions),
    )


@router.get("/translation-runs", response_model=TranslationRunListResponse)
def list_translation_runs(
    project_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
) -> TranslationRunListResponse:
    stmt = select(TranslationRun).order_by(TranslationRun.created_at.desc())
    if project_id is not None:
        stmt = stmt.where(TranslationRun.project_id == project_id)
    runs = list(db.scalars(stmt).all())
    return TranslationRunListResponse(
        items=[TranslationRunResponse.model_validate(r) for r in runs],
        total=len(runs),
    )


@router.get("/translation-runs/{run_id}", response_model=TranslationRunResponse)
def get_translation_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> TranslationRunResponse:
    run = db.get(TranslationRun, run_id)
    if run is None:
        raise AppError(
            "NOT_FOUND",
            "Translation run not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return TranslationRunResponse.model_validate(run)


@router.post("/translation-runs/{run_id}/cancel", response_model=TranslationRunResponse)
def cancel_translation_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> TranslationRunResponse:
    run = db.get(TranslationRun, run_id)
    if run is None:
        raise AppError(
            "NOT_FOUND",
            "Translation run not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if run.status not in ("completed", "cancelled"):
        run.status = "cancelling"
        db.commit()
        db.refresh(run)
    return TranslationRunResponse.model_validate(run)


@router.get("/projects/{project_id}/qa-flags", response_model=QAFlagSummaryResponse)
def get_project_qa_flags(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> QAFlagSummaryResponse:
    return TranslationService(db, settings).get_qa_flags_summary(project_id)
