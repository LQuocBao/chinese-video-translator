from __future__ import annotations

import json
import sys
import uuid
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from redis import Redis
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.orm import Session, sessionmaker

_API_ROOT = Path(__file__).resolve().parents[4] / "services" / "api"
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.models.entities import (  # noqa: E402
    JobEvent,
    MediaFile,
    OcrObservation,
    ProcessingJob,
    SubtitleEntry,
    SubtitleTrack,
)
from app.providers.ocr.base import PROFILE_FPS, OCROptions, OCRProvider, ROIBox  # noqa: E402
from app.providers.ocr.grouping import ObservationRecord, group_ocr_observations  # noqa: E402
from app.providers.ocr.sampling import sample_frames_by_pts  # noqa: E402

from ocr_worker.celery_app import celery_app  # noqa: E402
from ocr_worker.provider import PaddleOCRProvider  # noqa: E402


def _make_session() -> Session:
    settings = get_settings()
    engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)()


def _add_event(
    db: Session,
    job_id: uuid.UUID,
    event_type: str,
    message: str,
    *,
    stage: str | None = None,
    progress: float | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    max_seq = db.scalar(
        select(func.coalesce(func.max(JobEvent.seq), 0)).where(JobEvent.job_id == job_id)
    )
    db.add(
        JobEvent(
            job_id=job_id,
            seq=int(max_seq or 0) + 1,
            event_type=event_type,
            stage=stage,
            progress_percent=progress,
            message=message,
            payload=payload or {},
        )
    )


def run_ocr_job_core(
    db: Session,
    job_id: uuid.UUID,
    *,
    provider: OCRProvider | None = None,
    use_gpu_lock: bool = True,
) -> dict[str, Any]:
    """Execute an idempotent OCR job: sample frames by PTS, detect text, group, persist track."""
    settings = get_settings()
    job = db.get(ProcessingJob, job_id)
    if job is None:
        return {"status": "missing"}

    cfg = job.settings
    source_media = db.get(MediaFile, uuid.UUID(str(cfg["source_media_id"])))
    if source_media is None:
        job.status = "failed"
        job.error_code = "NOT_FOUND"
        job.error_message = "Source media not found."
        db.commit()
        return {"status": "failed"}

    job.status = "running"
    if job.started_at is None:
        job.started_at = datetime.now(UTC)
    job.current_stage = "sample_frames"
    _add_event(db, job.id, "stage_started", "Sampling video frames by PTS.", stage="sample_frames")
    db.commit()

    src_path = (settings.data_root_dir / source_media.storage_key).resolve()
    frames_dir = (settings.data_root_dir / f"projects/{job.project_id}/frames/{job.id}").resolve()

    profile = cfg.get("profile", "balanced")
    custom_roi_raw = cfg.get("custom_roi")
    custom_roi = ROIBox(**custom_roi_raw) if isinstance(custom_roi_raw, dict) else None
    options = OCROptions(
        profile=profile,
        roi_mode=cfg.get("roi_mode", "full_frame"),
        custom_roi=custom_roi,
        min_confidence=float(cfg.get("min_confidence", 0.55)),
        language=str(cfg.get("language", "ch")),
    )

    sampled = sample_frames_by_pts(
        src_path,
        frames_dir,
        profile=profile,
        ffmpeg_bin=settings.ffmpeg_bin,
    )
    job.progress_percent = 20.0
    job.current_stage = "ocr_detect"
    _add_event(
        db,
        job.id,
        "stage_started",
        f"Running OCR on {len(sampled)} sampled frames.",
        stage="ocr_detect",
        progress=20.0,
    )
    db.commit()

    # Clear prior observations for this job_id if retrying cleanly
    db.execute(delete(OcrObservation).where(OcrObservation.job_id == job.id))
    db.commit()

    active_provider = provider or PaddleOCRProvider(device_pref=settings.ocr_device)
    obs_records: list[ObservationRecord] = []
    raw_frames_dump: list[dict[str, Any]] = []

    redis_client: Redis | None = None
    gpu_lock: Any = None
    if use_gpu_lock:
        redis_client = Redis.from_url(settings.redis_url)
        gpu_lock = redis_client.lock("cvt:gpu_lock", timeout=3600, blocking_timeout=3600)
        gpu_lock.acquire(blocking=True)

    try:
        total_frames = max(1, len(sampled))
        for idx, frame in enumerate(sampled):
            db.refresh(job)
            if job.status == "cancelling":
                job.status = "cancelled"
                job.current_stage = "cancelled"
                _add_event(db, job.id, "job_cancelled", "OCR cancelled safely.", stage="cancelled")
                db.commit()
                return {"status": "cancelled", "observations": len(obs_records)}

            detections = active_provider.detect(frame.path, options)
            frame_dump: list[dict[str, Any]] = []
            for det in detections:
                obs_id = uuid.uuid4()
                db.add(
                    OcrObservation(
                        id=obs_id,
                        project_id=job.project_id,
                        job_id=job.id,
                        frame_pts_ms=frame.pts_ms,
                        text=det.text,
                        confidence=det.confidence,
                        polygon=det.polygon,
                        bbox=det.bbox,
                        language_script=det.language_script,
                    )
                )
                obs_records.append(
                    ObservationRecord(
                        obs_id=str(obs_id),
                        frame_pts_ms=frame.pts_ms,
                        text=det.text,
                        confidence=det.confidence,
                        bbox=det.bbox,
                    )
                )
                frame_dump.append(
                    {
                        "obs_id": str(obs_id),
                        "text": det.text,
                        "confidence": det.confidence,
                        "bbox": det.bbox,
                    }
                )
            raw_frames_dump.append({"pts_ms": frame.pts_ms, "detections": frame_dump})
            frame.path.unlink(missing_ok=True)
            job.progress_percent = round(20.0 + ((idx + 1) / total_frames) * 65.0, 2)
        db.commit()
    finally:
        if isinstance(active_provider, PaddleOCRProvider):
            active_provider.release()
        if gpu_lock is not None:
            with suppress(Exception):
                gpu_lock.release()
        if redis_client is not None:
            redis_client.close()

    # Temporal grouping into display events
    frame_interval_ms = int(round(1000.0 / PROFILE_FPS[profile]))
    grouped = group_ocr_observations(
        obs_records,
        total_sampled_frames=len(sampled),
        frame_interval_ms=frame_interval_ms,
        max_gap_ms=int(frame_interval_ms * 1.5),
        episode_duration_ms=source_media.duration_ms,
    )

    # Save raw OCR JSON artifact
    raw_key = f"projects/{job.project_id}/ocr/{job.id}_raw.json"
    raw_path = (settings.data_root_dir / raw_key).resolve()
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(json.dumps(raw_frames_dump, ensure_ascii=False, indent=2), encoding="utf-8")
    db.add(
        MediaFile(
            project_id=job.project_id,
            episode_id=job.episode_id,
            role="ocr_raw",
            original_name=f"ocr_{job.id}.json",
            storage_key=raw_key,
            mime_type="application/json",
            size_bytes=raw_path.stat().st_size,
            duration_ms=source_media.duration_ms,
            extra_metadata={"job_id": str(job.id), "profile": profile},
        )
    )

    # Idempotently create or refresh the separate `on_screen_text` track
    track = db.scalar(
        select(SubtitleTrack).where(
            SubtitleTrack.project_id == job.project_id,
            SubtitleTrack.episode_id == job.episode_id,
            SubtitleTrack.track_type == "on_screen_text",
            SubtitleTrack.source_kind == "ocr",
        )
    )
    if track is None:
        track = SubtitleTrack(
            project_id=job.project_id,
            episode_id=job.episode_id,
            track_type="on_screen_text",
            language=options.language,
            label="Chữ trên màn hình (OCR)",
            is_visible_default=True,
            source_kind="ocr",
        )
        db.add(track)
        db.flush()
    else:
        db.execute(
            delete(SubtitleEntry).where(
                SubtitleEntry.track_id == track.id,
                SubtitleEntry.status != "edited",
            )
        )

    for order_idx, ev in enumerate(grouped):
        db.add(
            SubtitleEntry(
                track_id=track.id,
                start_ms=ev.start_ms,
                end_ms=ev.end_ms,
                source_text=ev.text,
                translated_text=None,
                source_type="ocr",
                confidence=ev.confidence,
                status="ignored" if ev.is_static_watermark else "pending",
                bounding_box=ev.bbox,
                flags=ev.flags,
                extra_metadata={**ev.metadata, "job_id": str(job.id)},
                order_index=order_idx,
                version=1,
            )
        )

    job.status = "completed"
    job.progress_percent = 100.0
    job.current_stage = "completed"
    job.completed_at = datetime.now(UTC)
    _add_event(
        db,
        job.id,
        "job_completed",
        f"OCR completed: {len(obs_records)} observations grouped into {len(grouped)} events.",
        stage="completed",
        progress=100.0,
        payload={
            "observations": len(obs_records),
            "entries": len(grouped),
            "track_id": str(track.id),
        },
    )
    db.commit()
    return {
        "status": "completed",
        "observations": len(obs_records),
        "entries": len(grouped),
        "track_id": str(track.id),
    }


@celery_app.task(name="worker.ocr.run_episode")
def run_ocr_episode_task(job_id: str) -> dict[str, Any]:
    db = _make_session()
    try:
        return run_ocr_job_core(db, uuid.UUID(job_id), use_gpu_lock=True)
    except Exception as exc:
        job = db.get(ProcessingJob, uuid.UUID(job_id))
        if job is not None:
            job.status = "failed"
            job.error_code = "OCR_ERROR"
            job.error_message = str(exc)[:1000]
            _add_event(db, job.id, "job_failed", f"OCR failed: {exc}")
            db.commit()
        raise
    finally:
        db.close()
