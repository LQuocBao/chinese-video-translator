from __future__ import annotations

import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

_API_ROOT = Path(__file__).resolve().parents[4] / "services" / "api"
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.models.entities import JobEvent, MediaFile, ProcessingJob  # noqa: E402
from app.providers.media.ffmpeg import (  # noqa: E402
    extract_audio_16k_mono,
    generate_proxy_mp4,
    generate_thumbnails,
    generate_waveform_json,
)
from app.providers.media.ffprobe import probe_media  # noqa: E402

from video_worker.celery_app import celery_app  # noqa: E402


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


@celery_app.task(name="worker.media.analyze")
def analyze_media_task(job_id: str) -> dict[str, Any]:
    settings = get_settings()
    db = _make_session()
    try:
        job = db.get(ProcessingJob, uuid.UUID(job_id))
        if job is None:
            return {"status": "missing"}
        media_id = uuid.UUID(str(job.settings["media_id"]))
        media = db.get(MediaFile, media_id)
        if media is None:
            job.status = "failed"
            job.error_code = "NOT_FOUND"
            job.error_message = "Media file not found."
            db.commit()
            return {"status": "failed"}

        job.status = "running"
        job.started_at = datetime.now(UTC)
        job.current_stage = "ffprobe"
        _add_event(db, job.id, "stage_started", "Running ffprobe analysis.", stage="ffprobe")
        db.commit()

        src_path = (settings.data_root_dir / media.storage_key).resolve()
        probe = probe_media(src_path, ffprobe_bin=settings.ffprobe_bin)
        media.duration_ms = probe.duration_ms
        media.width = probe.width
        media.height = probe.height
        media.frame_rate = probe.frame_rate
        media.video_codec = probe.video_codec
        media.audio_codec = probe.audio_codec
        media.extra_metadata = {**media.extra_metadata, **probe.to_metadata_dict()}

        job.status = "completed"
        job.progress_percent = 100.0
        job.current_stage = "completed"
        job.completed_at = datetime.now(UTC)
        _add_event(
            db,
            job.id,
            "job_completed",
            "Media analysis completed.",
            stage="completed",
            progress=100.0,
        )
        db.commit()
        return {"status": "completed", "duration_ms": probe.duration_ms}
    except Exception as exc:
        job = db.get(ProcessingJob, uuid.UUID(job_id))
        if job is not None:
            job.status = "failed"
            job.error_code = "MEDIA_ANALYZE_ERROR"
            job.error_message = str(exc)[:1000]
            _add_event(db, job.id, "job_failed", f"Analyze failed: {exc}")
            db.commit()
        raise
    finally:
        db.close()


@celery_app.task(name="worker.media.generate_proxy")
def generate_proxy_task(job_id: str) -> dict[str, Any]:
    settings = get_settings()
    db = _make_session()
    try:
        job = db.get(ProcessingJob, uuid.UUID(job_id))
        if job is None:
            return {"status": "missing"}
        media = db.get(MediaFile, uuid.UUID(str(job.settings["media_id"])))
        if media is None:
            job.status = "failed"
            job.error_code = "NOT_FOUND"
            job.error_message = "Source media not found."
            db.commit()
            return {"status": "failed"}

        job.status = "running"
        job.started_at = datetime.now(UTC)
        job.current_stage = "proxy_video"
        _add_event(db, job.id, "stage_started", "Generating H.264/AAC proxy.", stage="proxy_video")
        db.commit()

        src_path = (settings.data_root_dir / media.storage_key).resolve()
        audio_idx = job.settings.get("audio_stream_index")
        max_height = int(job.settings.get("max_height", 720))

        # 1. Proxy MP4
        proxy_key = f"projects/{media.project_id}/media/{media.id}_proxy.mp4"
        proxy_path = (settings.data_root_dir / proxy_key).resolve()
        generate_proxy_mp4(
            src_path,
            proxy_path,
            max_height=max_height,
            audio_stream_index=audio_idx,
            ffmpeg_bin=settings.ffmpeg_bin,
        )
        proxy_probe = probe_media(proxy_path, ffprobe_bin=settings.ffprobe_bin)
        db.add(
            MediaFile(
                project_id=media.project_id,
                episode_id=media.episode_id,
                role="proxy",
                original_name=f"{Path(media.original_name).stem}_proxy.mp4",
                storage_key=proxy_key,
                mime_type="video/mp4",
                size_bytes=proxy_path.stat().st_size,
                duration_ms=proxy_probe.duration_ms,
                width=proxy_probe.width,
                height=proxy_probe.height,
                video_codec=proxy_probe.video_codec,
                audio_codec=proxy_probe.audio_codec,
                extra_metadata={"source_media_id": str(media.id)},
            )
        )
        job.progress_percent = 45.0
        job.current_stage = "waveform"
        _add_event(
            db,
            job.id,
            "stage_completed",
            "Proxy generated; extracting waveform.",
            stage="waveform",
            progress=45.0,
        )
        db.commit()

        # 2. Waveform JSON via 16 kHz mono WAV
        wav_key = f"projects/{media.project_id}/audio/{media.id}_16k.wav"
        wav_path = (settings.data_root_dir / wav_key).resolve()
        if not wav_path.exists():
            extract_audio_16k_mono(
                src_path,
                wav_path,
                audio_stream_index=audio_idx,
                ffmpeg_bin=settings.ffmpeg_bin,
            )
        wf_key = f"projects/{media.project_id}/media/{media.id}_waveform.json"
        wf_path = (settings.data_root_dir / wf_key).resolve()
        generate_waveform_json(wav_path, wf_path)
        db.add(
            MediaFile(
                project_id=media.project_id,
                episode_id=media.episode_id,
                role="waveform",
                original_name=f"{Path(media.original_name).stem}_waveform.json",
                storage_key=wf_key,
                mime_type="application/json",
                size_bytes=wf_path.stat().st_size,
                duration_ms=media.duration_ms,
                extra_metadata={"source_media_id": str(media.id)},
            )
        )
        job.progress_percent = 75.0
        job.current_stage = "thumbnails"
        db.commit()

        # 3. Sparse thumbnails
        thumbs_dir_key = f"projects/{media.project_id}/media/{media.id}_thumbs"
        thumbs = generate_thumbnails(
            src_path,
            (settings.data_root_dir / thumbs_dir_key).resolve(),
            duration_ms=media.duration_ms or 1000,
            ffmpeg_bin=settings.ffmpeg_bin,
        )
        for thumb in thumbs:
            db.add(
                MediaFile(
                    project_id=media.project_id,
                    episode_id=media.episode_id,
                    role="thumbnail",
                    original_name=thumb.name,
                    storage_key=f"{thumbs_dir_key}/{thumb.name}",
                    mime_type="image/jpeg",
                    size_bytes=thumb.stat().st_size,
                    extra_metadata={"source_media_id": str(media.id)},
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
            f"Proxy, waveform, and {len(thumbs)} thumbnails generated.",
            stage="completed",
            progress=100.0,
        )
        db.commit()
        return {"status": "completed", "thumbnails": len(thumbs)}
    except Exception as exc:
        job = db.get(ProcessingJob, uuid.UUID(job_id))
        if job is not None:
            job.status = "failed"
            job.error_code = "PROXY_ERROR"
            job.error_message = str(exc)[:1000]
            _add_event(db, job.id, "job_failed", f"Proxy generation failed: {exc}")
            db.commit()
        raise
    finally:
        db.close()
