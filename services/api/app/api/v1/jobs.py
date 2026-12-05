from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_execution_backend
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.providers.execution.base import ExecutionBackend
from app.schemas.jobs import JobEventListResponse, JobEventResponse, JobResponse
from app.services.jobs import JobService

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> JobResponse:
    job = JobService(db, settings, execution).get_job(job_id)
    return JobResponse.model_validate(job)


@router.get("/{job_id}/events", response_model=JobEventListResponse)
def get_job_events(
    job_id: uuid.UUID,
    after_seq: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> JobEventListResponse:
    events = JobService(db, settings, execution).list_events(job_id, after_seq=after_seq)
    return JobEventListResponse(
        items=[JobEventResponse.model_validate(ev) for ev in events],
        total=len(events),
    )


@router.post("/{job_id}/cancel", response_model=JobResponse)
def cancel_job(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> JobResponse:
    job = JobService(db, settings, execution).cancel_job(job_id)
    return JobResponse.model_validate(job)


@router.post("/{job_id}/retry", response_model=JobResponse)
def retry_job(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> JobResponse:
    job = JobService(db, settings, execution).retry_job(job_id)
    return JobResponse.model_validate(job)
