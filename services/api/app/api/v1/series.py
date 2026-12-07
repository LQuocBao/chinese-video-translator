from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.project import EpisodeSummary
from app.schemas.publishing import ClipResponse
from app.schemas.series import (
    AutoSplitRequest,
    AutoSplitResponse,
    BulkClipReviewRequest,
    BulkClipReviewResponse,
    EpisodeReorderRequest,
    EpisodeUpdateRequest,
    SeriesImportFolderRequest,
    SeriesImportFolderResponse,
    SeriesStatusResponse,
    SplitRunResponse,
)
from app.services.series import SeriesService
from app.services.splitter import SplitterService

router = APIRouter(tags=["series"])


@router.post(
    "/projects/{project_id}/episodes/import-folder",
    response_model=SeriesImportFolderResponse,
)
def import_series_folder(
    project_id: uuid.UUID,
    payload: SeriesImportFolderRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SeriesImportFolderResponse:
    episodes, count = SeriesService(db, settings).import_folder(project_id, payload)
    return SeriesImportFolderResponse(
        episodes=[EpisodeSummary.model_validate(e) for e in episodes],
        imported_count=count,
    )


@router.patch(
    "/projects/{project_id}/episodes/reorder",
    response_model=list[EpisodeSummary],
)
def reorder_episodes(
    project_id: uuid.UUID,
    payload: EpisodeReorderRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[EpisodeSummary]:
    eps = SeriesService(db, settings).reorder_episodes(project_id, payload.episode_ids)
    return [EpisodeSummary.model_validate(e) for e in eps]


@router.patch("/episodes/{episode_id}", response_model=EpisodeSummary)
def update_episode(
    episode_id: uuid.UUID,
    payload: EpisodeUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EpisodeSummary:
    ep = SeriesService(db, settings).update_episode(episode_id, payload.label)
    return EpisodeSummary.model_validate(ep)


@router.get("/projects/{project_id}/series/status", response_model=SeriesStatusResponse)
def get_series_status(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SeriesStatusResponse:
    return SeriesService(db, settings).get_series_status(project_id)


@router.post("/episodes/{episode_id}/auto-split", response_model=AutoSplitResponse)
def auto_split_episode(
    episode_id: uuid.UUID,
    payload: AutoSplitRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AutoSplitResponse:
    run, clips = SplitterService(db, settings).auto_split_episode(episode_id, payload)
    return AutoSplitResponse(
        split_runs=[SplitRunResponse.model_validate(run)],
        clips=[ClipResponse.model_validate(c) for c in clips],
    )


@router.post("/projects/{project_id}/auto-split", response_model=AutoSplitResponse)
def auto_split_project(
    project_id: uuid.UUID,
    payload: AutoSplitRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AutoSplitResponse:
    runs, clips = SplitterService(db, settings).auto_split_project(project_id, payload)
    return AutoSplitResponse(
        split_runs=[SplitRunResponse.model_validate(r) for r in runs],
        clips=[ClipResponse.model_validate(c) for c in clips],
    )


@router.post("/projects/{project_id}/clips/bulk-review", response_model=BulkClipReviewResponse)
def bulk_review_clips(
    project_id: uuid.UUID,
    payload: BulkClipReviewRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BulkClipReviewResponse:
    clips = SplitterService(db, settings).bulk_review_clips(project_id, payload)
    return BulkClipReviewResponse(
        updated_count=len(clips),
        clips=[ClipResponse.model_validate(c) for c in clips],
    )
