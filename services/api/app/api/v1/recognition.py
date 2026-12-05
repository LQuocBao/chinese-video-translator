from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_execution_backend
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models.entities import (
    FusionMatch,
    OcrObservation,
    Project,
    SubtitleEntry,
    SubtitleTrack,
)
from app.providers.execution.base import ExecutionBackend
from app.schemas.jobs import ASRJobRequest, JobFanoutResponse, JobResponse
from app.schemas.ocr_fusion import (
    EmbeddedSubtitleExtractRequest,
    OCRJobRequest,
    RecognitionSummaryResponse,
)
from app.schemas.tracks import SubtitleTrackResponse
from app.services.jobs import JobService
from app.services.subtitles import SubtitleImportService

router = APIRouter(tags=["recognition"])


@router.post(
    "/projects/{project_id}/recognition/asr",
    response_model=JobFanoutResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def enqueue_asr(
    project_id: uuid.UUID,
    payload: ASRJobRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> JobFanoutResponse:
    req = payload or ASRJobRequest()
    jobs = JobService(db, settings, execution).enqueue_asr_jobs(project_id, req)
    return JobFanoutResponse(
        jobs=[JobResponse.model_validate(job) for job in jobs],
        total=len(jobs),
    )


@router.post(
    "/projects/{project_id}/recognition/ocr",
    response_model=JobFanoutResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def enqueue_ocr(
    project_id: uuid.UUID,
    payload: OCRJobRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> JobFanoutResponse:
    req = payload or OCRJobRequest()
    jobs = JobService(db, settings, execution).enqueue_ocr_jobs(project_id, req)
    return JobFanoutResponse(
        jobs=[JobResponse.model_validate(job) for job in jobs],
        total=len(jobs),
    )


@router.post(
    "/projects/{project_id}/recognition/embedded-subtitles",
    response_model=SubtitleTrackResponse,
    status_code=status.HTTP_201_CREATED,
)
def extract_embedded_subtitles(
    project_id: uuid.UUID,
    payload: EmbeddedSubtitleExtractRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SubtitleTrackResponse:
    track, _count = SubtitleImportService(db, settings).extract_embedded_subtitle(
        project_id,
        stream_index=payload.stream_index,
        episode_id=payload.episode_id,
        label=payload.label,
    )
    return SubtitleTrackResponse.model_validate(track)


@router.get(
    "/projects/{project_id}/recognition/summary",
    response_model=RecognitionSummaryResponse,
)
def get_recognition_summary(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> RecognitionSummaryResponse:
    if db.get(Project, project_id) is None:
        raise AppError(
            "NOT_FOUND",
            "Project not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    def _count_entries(track_type: str) -> int:
        stmt = (
            select(func.count())
            .select_from(SubtitleEntry)
            .join(SubtitleTrack, SubtitleEntry.track_id == SubtitleTrack.id)
            .where(
                SubtitleTrack.project_id == project_id,
                SubtitleTrack.track_type == track_type,
                SubtitleEntry.deleted_at.is_(None),
            )
        )
        return int(db.scalar(stmt) or 0)

    obs_count = int(
        db.scalar(
            select(func.count())
            .select_from(OcrObservation)
            .where(OcrObservation.project_id == project_id)
        )
        or 0
    )
    match_count = int(
        db.scalar(
            select(func.count())
            .select_from(FusionMatch)
            .where(FusionMatch.project_id == project_id)
        )
        or 0
    )

    return RecognitionSummaryResponse(
        project_id=project_id,
        dialogue_entries=_count_entries("dialogue"),
        ocr_entries=_count_entries("on_screen_text"),
        ocr_observations=obs_count,
        embedded_or_imported_entries=_count_entries("embedded_source"),
        fusion_matches=match_count,
    )
