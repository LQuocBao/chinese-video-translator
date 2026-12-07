from __future__ import annotations

import mimetypes
import re
import uuid

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_execution_backend
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models.entities import MediaFile
from app.providers.execution.base import ExecutionBackend
from app.schemas.jobs import JobResponse
from app.schemas.media import (
    MediaFileResponse,
    MediaImportRequest,
    MediaListResponse,
    ProxyJobRequest,
)
from app.services.jobs import JobService
from app.services.media import MediaService, iter_file_range

router = APIRouter(tags=["media"])
_RANGE_RE = re.compile(r"^bytes=(\d+)-(\d*)$")


@router.post(
    "/projects/{project_id}/media/import",
    response_model=MediaFileResponse,
    status_code=status.HTTP_201_CREATED,
)
def import_local_media(
    project_id: uuid.UUID,
    payload: MediaImportRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MediaFileResponse:
    media = MediaService(db, settings).import_local_media(
        project_id,
        local_path=payload.local_path,
        episode_id=payload.episode_id,
        audio_stream_index=payload.audio_stream_index,
    )
    return MediaFileResponse.model_validate(media)


@router.post(
    "/projects/{project_id}/media/upload",
    response_model=MediaFileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_media(
    project_id: uuid.UUID,
    file: UploadFile = File(...),
    episode_id: uuid.UUID | None = Query(default=None),
    audio_stream_index: int | None = Query(default=None, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MediaFileResponse:
    media = await MediaService(db, settings).upload_media(
        project_id,
        file,
        episode_id=episode_id,
        audio_stream_index=audio_stream_index,
    )
    return MediaFileResponse.model_validate(media)


@router.get("/projects/{project_id}/media", response_model=MediaListResponse)
def list_project_media(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MediaListResponse:
    items = MediaService(db, settings).list_project_media(project_id)
    return MediaListResponse(
        items=[MediaFileResponse.model_validate(item) for item in items],
        total=len(items),
    )


@router.get("/media/{media_id}/metadata", response_model=MediaFileResponse)
def get_media_metadata(
    media_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MediaFileResponse:
    media = MediaService(db, settings).get_media(media_id)
    return MediaFileResponse.model_validate(media)


@router.get("/media/{media_id}/stream")
def stream_media(
    media_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    service = MediaService(db, settings)
    media = service.get_media(media_id)
    file_path = service.resolve_media_path(media)
    file_size = file_path.stat().st_size
    content_type = (
        media.mime_type
        or mimetypes.guess_type(media.original_name)[0]
        or "application/octet-stream"
    )

    range_header = request.headers.get("range")
    if not range_header:
        return StreamingResponse(
            iter_file_range(file_path, 0, file_size),
            status_code=status.HTTP_200_OK,
            media_type=content_type,
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": str(file_size),
            },
        )

    match = _RANGE_RE.match(range_header.strip())
    if not match:
        raise AppError(
            "VALIDATION_ERROR",
            "Malformed Range header.",
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
        )

    start = int(match.group(1))
    end = int(match.group(2)) if match.group(2) else file_size - 1
    end = min(end, file_size - 1)
    if start >= file_size or start > end:
        raise AppError(
            "VALIDATION_ERROR",
            "Requested range is out of bounds.",
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
        )

    length = end - start + 1
    return StreamingResponse(
        iter_file_range(file_path, start, length),
        status_code=status.HTTP_206_PARTIAL_CONTENT,
        media_type=content_type,
        headers={
            "Accept-Ranges": "bytes",
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Content-Length": str(length),
        },
    )


@router.post(
    "/media/{media_id}/analyze",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def enqueue_analyze(
    media_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> JobResponse:
    media = MediaService(db, settings).get_media(media_id)
    job = JobService(db, settings, execution).enqueue_media_job(
        media=media,
        job_type="analyze",
        task_name="worker.media.analyze",
    )
    return JobResponse.model_validate(job)


@router.post(
    "/media/{media_id}/proxy",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def enqueue_proxy(
    media_id: uuid.UUID,
    payload: ProxyJobRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    execution: ExecutionBackend = Depends(get_execution_backend),
) -> JobResponse:
    req = payload or ProxyJobRequest()
    media = MediaService(db, settings).get_media(media_id)
    job = JobService(db, settings, execution).enqueue_media_job(
        media=media,
        job_type="proxy",
        task_name="worker.media.generate_proxy",
        job_settings=req.model_dump(),
    )
    return JobResponse.model_validate(job)


@router.get("/media/{media_id}/waveform")
def get_media_waveform(
    media_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    service = MediaService(db, settings)
    source = service.get_media(media_id)
    wf_media = db.scalar(
        select(MediaFile)
        .where(MediaFile.project_id == source.project_id, MediaFile.role == "waveform")
        .order_by(MediaFile.created_at.desc())
    )
    if wf_media is None:
        return JSONResponse(content={"duration_ms": source.duration_ms or 0, "peaks": []})
    path = service.resolve_media_path(wf_media)
    return Response(content=path.read_text(encoding="utf-8"), media_type="application/json")


@router.get("/media/{media_id}/thumbnails")
def list_media_thumbnails(
    media_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MediaListResponse:
    source = MediaService(db, settings).get_media(media_id)
    thumbs = list(
        db.scalars(
            select(MediaFile)
            .where(MediaFile.project_id == source.project_id, MediaFile.role == "thumbnail")
            .order_by(MediaFile.original_name.asc())
        ).all()
    )
    return MediaListResponse(
        items=[MediaFileResponse.model_validate(t) for t in thumbs],
        total=len(thumbs),
    )
