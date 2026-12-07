from __future__ import annotations

import sys
import uuid
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from redis import Redis
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

_API_ROOT = Path(__file__).resolve().parents[4] / "services" / "api"
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.models.entities import ExportJob, MediaFile  # noqa: E402
from app.providers.media.export_renderer import (  # noqa: E402
    RegionMask,
    RenderOptions,
    render_exported_video,
)
from app.services.export import FONTS_DIR  # noqa: E402

from video_worker.celery_app import celery_app  # noqa: E402


def _make_session() -> Session:
    settings = get_settings()
    engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)()


def run_export_job_core(
    db: Session,
    export_id: uuid.UUID,
    *,
    use_gpu_lock: bool = True,
) -> dict[str, Any]:
    settings = get_settings()
    job = db.get(ExportJob, export_id)
    if job is None:
        return {"status": "missing"}

    job.status = "running"
    db.commit()

    style_cfg = job.style_settings or {}
    source_media_id = uuid.UUID(str(style_cfg["source_media_id"]))
    source_media = db.get(MediaFile, source_media_id)
    if source_media is None:
        job.status = "failed"
        job.error_message = "Source media not found."
        db.commit()
        return {"status": "failed"}

    src_path = (settings.data_root_dir / source_media.storage_key).resolve()
    ass_path = (settings.data_root_dir / str(style_cfg["ass_storage_key"])).resolve()
    ext = job.container or "mp4"
    suffix = "_preview" if job.is_preview else ""
    custom_key = style_cfg.get("output_storage_key")
    out_key = (
        str(custom_key)
        if custom_key and not job.is_preview
        else f"projects/{job.project_id}/exports/{job.id}{suffix}.{ext}"
    )
    out_path = (settings.data_root_dir / out_key).resolve()

    masks = [RegionMask(**m) for m in (job.region_masks or [])]
    time_range = job.time_range_ms or {}
    is_clip = (not job.is_preview) and ("start_ms" in time_range and "end_ms" in time_range)
    options = RenderOptions(
        burn_mode=job.burn_mode,
        container=ext,
        original_subtitle_mode=job.original_subtitle_mode,
        region_masks=masks,
        use_nvenc=bool(style_cfg.get("use_nvenc", True)),
        crf=int(style_cfg.get("crf", 20)),
        is_preview=job.is_preview,
        preview_start_ms=int(time_range.get("start_ms", 0)),
        preview_duration_ms=int(time_range.get("duration_ms", 30_000)),
        clip_start_ms=int(time_range["start_ms"]) if is_clip else None,
        clip_end_ms=int(time_range["end_ms"]) if is_clip else None,
        max_width=style_cfg.get("max_width"),
        max_height=style_cfg.get("max_height"),
        max_fps=style_cfg.get("max_fps"),
        gop_s=style_cfg.get("gop_s"),
        audio_stream_index=style_cfg.get("audio_stream_index"),
    )

    redis_client: Redis | None = None
    gpu_lock: Any = None
    if use_gpu_lock and options.burn_mode == "hard" and options.use_nvenc:
        redis_client = Redis.from_url(settings.redis_url)
        gpu_lock = redis_client.lock("cvt:gpu_lock", timeout=7200, blocking_timeout=7200)
        gpu_lock.acquire(blocking=True)

    try:
        res = render_exported_video(
            source_video=src_path,
            ass_path=ass_path,
            fonts_dir=FONTS_DIR,
            output_path=out_path,
            options=options,
            ffmpeg_bin=settings.ffmpeg_bin,
            ffprobe_bin=settings.ffprobe_bin,
        )
    finally:
        if gpu_lock is not None:
            with suppress(Exception):
                gpu_lock.release()
        if redis_client is not None:
            redis_client.close()

    out_media = MediaFile(
        project_id=job.project_id,
        episode_id=source_media.episode_id,
        role="export",
        original_name=out_path.name,
        storage_key=out_key,
        mime_type="video/x-matroska" if ext == "mkv" else "video/mp4",
        size_bytes=out_path.stat().st_size,
        duration_ms=res.probe.duration_ms,
        width=res.probe.width,
        height=res.probe.height,
        frame_rate=res.probe.frame_rate,
        video_codec=res.probe.video_codec,
        audio_codec=res.probe.audio_codec,
        extra_metadata={**res.probe.to_metadata_dict(), "encoder_used": res.encoder_used},
    )
    db.add(out_media)
    db.flush()

    job.video_encoder = res.encoder_used
    job.output_media_file_id = out_media.id
    job.status = "completed"
    job.completed_at = datetime.now(UTC)
    db.commit()
    return {
        "status": "completed",
        "export_id": str(job.id),
        "encoder": res.encoder_used,
        "duration_ms": res.probe.duration_ms,
    }


@celery_app.task(name="worker.export.render")
def render_export_task(export_id: str) -> dict[str, Any]:
    db = _make_session()
    try:
        return run_export_job_core(db, uuid.UUID(export_id), use_gpu_lock=True)
    except Exception as exc:
        job = db.get(ExportJob, uuid.UUID(export_id))
        if job is not None:
            job.status = "failed"
            job.error_message = str(exc)[:1000]
            db.commit()
        raise
    finally:
        db.close()
