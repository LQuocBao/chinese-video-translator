from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_execution_backend
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.providers.execution.base import ExecutionBackend
from app.schemas.jobs import ASRJobRequest, JobFanoutResponse, JobResponse
from app.services.jobs import JobService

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
