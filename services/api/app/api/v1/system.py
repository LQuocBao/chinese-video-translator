from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_execution_backend
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.providers.execution.base import ExecutionBackend
from app.schemas.system import CapabilitiesResponse, HealthResponse, WorkerHealthResponse
from app.services.capabilities import detect_capabilities
from app.services.cleanup import CleanupService

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def get_health(
    db: Session = Depends(get_db),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> HealthResponse:
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"

    worker_health = execution.ping_workers()
    overall = (
        "ok"
        if db_status == "ok" and worker_health.broker_reachable and worker_health.workers_online > 0
        else "degraded"
    )
    return HealthResponse(
        status=overall,
        api="ok",
        database=db_status,
        worker=WorkerHealthResponse(**asdict(worker_health)),
    )


@router.get("/system/capabilities", response_model=CapabilitiesResponse)
def get_capabilities(
    settings: Settings = Depends(get_settings),
) -> CapabilitiesResponse:
    caps = detect_capabilities(settings)
    return CapabilitiesResponse.model_validate(asdict(caps))


class CleanupResponse(BaseModel):
    removed_files: int
    removed_dirs: int
    reclaimed_bytes: int


@router.post("/system/cleanup", response_model=CleanupResponse)
def run_system_cleanup(
    max_age_hours: float = Query(default=24.0, ge=0.0, le=8760.0),
    settings: Settings = Depends(get_settings),
) -> CleanupResponse:
    summary = CleanupService(settings).run_cleanup(max_age_hours=max_age_hours)
    return CleanupResponse(**asdict(summary))
