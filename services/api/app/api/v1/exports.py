from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_execution_backend
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models.entities import ExportJob
from app.providers.execution.base import ExecutionBackend
from app.providers.subtitles.exporter import SubtitleStyleConfig
from app.schemas.export import (
    ExportCreateRequest,
    ExportJobResponse,
    PreviewExportRequest,
)
from app.schemas.publishing import (
    BatchExportRequest,
    BatchExportResponse,
    BatchExportStatusResponse,
    ExportValidationRequest,
    ExportValidationResponse,
)
from app.services.export import FONTS_DIR, ExportService

router = APIRouter(tags=["exports"])


@router.post(
    "/projects/{project_id}/exports",
    response_model=ExportJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_export(
    project_id: uuid.UUID,
    payload: ExportCreateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> ExportJobResponse:
    job = ExportService(db, settings, execution).create_export(project_id, payload)
    return ExportJobResponse.model_validate(job)


@router.post(
    "/projects/{project_id}/exports/preview",
    response_model=ExportJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_preview_export(
    project_id: uuid.UUID,
    payload: PreviewExportRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> ExportJobResponse:
    job = ExportService(db, settings, execution).create_preview_export(project_id, payload)
    return ExportJobResponse.model_validate(job)


@router.post(
    "/projects/{project_id}/exports/validate",
    response_model=ExportValidationResponse,
)
def validate_export(
    project_id: uuid.UUID,
    payload: ExportValidationRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> ExportValidationResponse:
    return ExportService(db, settings, execution).validate_export(project_id, payload)


@router.post(
    "/projects/{project_id}/exports/batch",
    response_model=BatchExportResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_batch_export(
    project_id: uuid.UUID,
    payload: BatchExportRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> BatchExportResponse:
    res = ExportService(db, settings, execution).create_batch_export(project_id, payload)
    return BatchExportResponse(
        batch_id=res.batch_id,
        jobs=[ExportJobResponse.model_validate(j) for j in res.jobs],
    )


@router.get("/export-batches/{batch_id}", response_model=BatchExportStatusResponse)
def get_batch_status(
    batch_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> BatchExportStatusResponse:
    res = ExportService(db, settings, execution).get_batch_status(batch_id)
    return BatchExportStatusResponse(
        batch_id=res.batch_id,
        total=res.total,
        completed=res.completed,
        failed=res.failed,
        running=res.running,
        queued=res.queued,
        jobs=[ExportJobResponse.model_validate(j) for j in res.jobs],
    )


@router.get("/projects/{project_id}/exports/manifest", response_model=None)
def get_publishing_manifest(
    project_id: uuid.UUID,
    format: str = Query(default="json", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> Response:
    svc = ExportService(db, settings, execution)
    manifest = svc.build_manifest(project_id)
    if format == "csv":
        csv_text = svc.render_manifest_csv(manifest)
        return Response(
            content=csv_text.encode("utf-8-sig"),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="manifest_{project_id}.csv"'
            },
        )
    return Response(
        content=manifest.model_dump_json(indent=2),
        media_type="application/json; charset=utf-8",
    )


@router.get("/projects/{project_id}/exports/preview-ass")
def get_live_preview_ass(
    project_id: uuid.UUID,
    track_ids: list[uuid.UUID] = Query(...),
    display_width: int = Query(default=1280, ge=2, le=7680),
    display_height: int = Query(default=720, ge=2, le=4320),
    font_name: str = Query(default="Noto Sans"),
    font_size_pct: float = Query(default=4.8, ge=1.5, le=12.0),
    primary_color: str = Query(default="#FFFFFF"),
    margin_v_pct: float = Query(default=5.5, ge=1.0, le=30.0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> Response:
    """Serve live ASS content matching the exact export ASS renderer for JASSUB preview."""
    ass_text = ExportService(db, settings, execution).build_ass_for_preview(
        project_id,
        track_ids=track_ids,
        display_width=display_width,
        display_height=display_height,
        style=SubtitleStyleConfig(
            font_name=font_name,
            font_size_pct=font_size_pct,
            primary_color=primary_color,
            margin_v_pct=margin_v_pct,
        ),
    )
    return Response(content=ass_text, media_type="text/plain; charset=utf-8")


@router.get("/projects/{project_id}/exports", response_model=list[ExportJobResponse])
def list_exports(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[ExportJobResponse]:
    rows = list(
        db.scalars(
            select(ExportJob)
            .where(ExportJob.project_id == project_id)
            .order_by(ExportJob.created_at.desc())
        ).all()
    )
    return [ExportJobResponse.model_validate(r) for r in rows]


@router.get("/exports/{export_id}", response_model=ExportJobResponse)
def get_export(
    export_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> ExportJobResponse:
    job = ExportService(db, settings, execution).get_export(export_id)
    return ExportJobResponse.model_validate(job)


@router.get("/exports/{export_id}/download")
def download_export(
    export_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> FileResponse:
    path, filename, media_type = ExportService(db, settings, execution).resolve_download_file(
        export_id
    )
    return FileResponse(path=path, filename=filename, media_type=media_type)


@router.get("/fonts/{font_file}")
def get_bundled_font(font_file: str) -> FileResponse:
    safe_name = font_file.strip()
    if "/" in safe_name or "\\" in safe_name or ".." in safe_name:
        raise AppError("PATH_NOT_ALLOWED", "Invalid font name.", status_code=403)
    target = (FONTS_DIR / safe_name).resolve()
    if not target.is_file():
        raise AppError("NOT_FOUND", "Font file not found.", status_code=404)
    return FileResponse(path=target, filename=target.name, media_type="font/ttf")
