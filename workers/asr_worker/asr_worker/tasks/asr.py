from __future__ import annotations

import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.orm import Session, sessionmaker

_API_ROOT = Path(__file__).resolve().parents[4] / "services" / "api"
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.models.entities import (  # noqa: E402
    Episode,
    JobEvent,
    MediaFile,
    ProcessingJob,
    ProcessingSegment,
    SubtitleEntry,
    SubtitleTrack,
)
from app.providers.asr.base import ASROptions, ASRProvider, ASRSegment  # noqa: E402
from app.providers.asr.reconcile import (  # noqa: E402
    plan_audio_chunks,
    reconcile_chunk_segments,
    to_absolute_segment,
)
from app.providers.media.ffmpeg import extract_audio_16k_mono, slice_audio_chunk  # noqa: E402

from asr_worker.celery_app import celery_app  # noqa: E402
from asr_worker.gpu_lock import gpu_semaphore  # noqa: E402
from asr_worker.provider import FasterWhisperProvider  # noqa: E402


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


def run_asr_job_core(
    db: Session,
    job_id: uuid.UUID,
    *,
    provider: ASRProvider | None = None,
    use_gpu_lock: bool = True,
) -> dict[str, Any]:
    """Execute an idempotent, checkpointed ASR job for one episode."""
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
    job.current_stage = "extract_audio"
    _add_event(db, job.id, "stage_started", "Preparing 16 kHz mono audio.", stage="extract_audio")
    db.commit()

    src_path = (settings.data_root_dir / source_media.storage_key).resolve()
    audio_idx = cfg.get("audio_stream_index")
    if audio_idx is None:
        audio_idx = source_media.extra_metadata.get("selected_audio_stream_index")

    wav_key = f"projects/{job.project_id}/audio/{source_media.id}_16k.wav"
    wav_path = (settings.data_root_dir / wav_key).resolve()
    if not wav_path.exists():
        extract_audio_16k_mono(
            src_path,
            wav_path,
            audio_stream_index=audio_idx,
            ffmpeg_bin=settings.ffmpeg_bin,
        )
        db.add(
            MediaFile(
                project_id=job.project_id,
                episode_id=job.episode_id,
                role="extracted_audio",
                original_name=f"{Path(source_media.original_name).stem}_16k.wav",
                storage_key=wav_key,
                mime_type="audio/wav",
                size_bytes=wav_path.stat().st_size,
                duration_ms=source_media.duration_ms,
                extra_metadata={"source_media_id": str(source_media.id)},
            )
        )
        db.commit()

    duration_ms = source_media.duration_ms or 1000
    chunk_ms = int(cfg.get("chunk_ms", 45_000))
    overlap_ms = int(cfg.get("overlap_ms", 3_000))
    planned = plan_audio_chunks(duration_ms, chunk_ms=chunk_ms, overlap_ms=overlap_ms)

    # Idempotently create processing_segments rows if missing
    existing_segs = {
        s.segment_index: s
        for s in db.scalars(
            select(ProcessingSegment).where(ProcessingSegment.job_id == job.id)
        ).all()
    }
    for idx, start_ms, end_ms in planned:
        if idx not in existing_segs:
            seg = ProcessingSegment(
                job_id=job.id,
                project_id=job.project_id,
                segment_index=idx,
                start_ms=start_ms,
                end_ms=end_ms,
                status="pending",
            )
            db.add(seg)
            existing_segs[idx] = seg
    db.commit()

    options = ASROptions(
        language=cfg.get("language", "zh"),
        model_name=str(cfg.get("model_name") or settings.asr_model_default),
        compute_type=str(cfg.get("compute_type") or settings.asr_compute_type),
        vad_filter=bool(cfg.get("vad_filter", True)),
        condition_on_previous_text=bool(cfg.get("condition_on_previous_text", False)),
        initial_prompt=cfg.get("initial_prompt"),
        opencc_mode=cfg.get("opencc_mode"),
    )
    active_provider = provider or FasterWhisperProvider(
        device_pref=settings.asr_device,
        download_root=settings.model_cache_dir / "asr",
    )

    chunks_dir = (settings.data_root_dir / f"projects/{job.project_id}/asr/{job.id}").resolve()
    chunks_dir.mkdir(parents=True, exist_ok=True)

    total_chunks = max(1, len(planned))
    skipped_chunks = 0
    executed_chunks = 0

    for idx, start_ms, end_ms in planned:
        db.refresh(job)
        if job.status == "cancelling":
            job.status = "cancelled"
            job.current_stage = "cancelled"
            _add_event(
                db,
                job.id,
                "job_cancelled",
                f"Cancelled safely before chunk {idx}.",
                stage="cancelled",
            )
            db.commit()
            return {"status": "cancelled", "executed": executed_chunks, "skipped": skipped_chunks}

        seg_row = existing_segs[idx]
        if seg_row.status == "completed":
            skipped_chunks += 1
            continue

        seg_row.status = "running"
        job.current_stage = f"asr_chunk_{idx + 1}_of_{total_chunks}"
        db.commit()

        chunk_wav = chunks_dir / f"chunk_{idx:04d}.wav"
        slice_audio_chunk(
            wav_path,
            chunk_wav,
            start_ms=start_ms,
            end_ms=end_ms,
            ffmpeg_bin=settings.ffmpeg_bin,
        )

        if use_gpu_lock:
            with gpu_semaphore(settings.redis_url):
                result = active_provider.transcribe(chunk_wav, options)
        else:
            result = active_provider.transcribe(chunk_wav, options)

        chunk_wav.unlink(missing_ok=True)

        seg_row.status = "completed"
        seg_row.completed_stage = "asr"
        seg_row.output_metadata = {
            "provider": result.provider_name,
            "model_name": result.model_name,
            "compute_type": result.compute_type,
            "device": result.device,
            "language": result.language,
            "raw_segments": result.raw_payload.get("segments", []),
        }
        executed_chunks += 1
        completed_count = skipped_chunks + executed_chunks
        job.progress_percent = round((completed_count / total_chunks) * 90.0, 2)
        _add_event(
            db,
            job.id,
            "segment_completed",
            f"Completed ASR chunk {idx + 1}/{total_chunks}.",
            stage="asr",
            progress=job.progress_percent,
            payload={"segment_index": idx},
        )
        db.commit()

    # Reconcile all chunk segments into episode-absolute ms entries
    all_abs_segments: list[ASRSegment] = []
    raw_dump: list[dict[str, Any]] = []
    ordered_segs = sorted(existing_segs.values(), key=lambda s: s.segment_index)
    for seg_row in ordered_segs:
        meta = seg_row.output_metadata or {}
        raw_segs = meta.get("raw_segments", [])
        raw_dump.append(
            {
                "segment_index": seg_row.segment_index,
                "start_ms": seg_row.start_ms,
                "end_ms": seg_row.end_ms,
                "meta": {k: v for k, v in meta.items() if k != "raw_segments"},
                "segments": raw_segs,
            }
        )
        for rs in raw_segs:
            text_val = str(rs.get("normalized_text") or rs.get("text") or "").strip()
            if not text_val:
                continue
            abs_seg = to_absolute_segment(
                chunk_index=seg_row.segment_index,
                chunk_start_ms=seg_row.start_ms,
                rel_start_s=float(rs["start"]),
                rel_end_s=float(rs["end"]),
                episode_duration_ms=duration_ms,
                text=text_val,
                avg_logprob=rs.get("avg_logprob"),
                no_speech_prob=rs.get("no_speech_prob"),
                options=options,
            )
            all_abs_segments.append(abs_seg)

    reconciled = reconcile_chunk_segments(all_abs_segments)

    # Persist raw ASR JSON artifact
    raw_key = f"projects/{job.project_id}/asr/{job.id}_raw.json"
    raw_path = (settings.data_root_dir / raw_key).resolve()
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(json.dumps(raw_dump, ensure_ascii=False, indent=2), encoding="utf-8")
    db.add(
        MediaFile(
            project_id=job.project_id,
            episode_id=job.episode_id,
            role="asr_raw",
            original_name=f"asr_{job.id}.json",
            storage_key=raw_key,
            mime_type="application/json",
            size_bytes=raw_path.stat().st_size,
            duration_ms=duration_ms,
            extra_metadata={"job_id": str(job.id), "model_name": options.model_name},
        )
    )

    # Idempotently create or refresh the episode's ASR dialogue track
    track = db.scalar(
        select(SubtitleTrack).where(
            SubtitleTrack.project_id == job.project_id,
            SubtitleTrack.episode_id == job.episode_id,
            SubtitleTrack.track_type == "dialogue",
            SubtitleTrack.source_kind == "asr",
        )
    )
    if track is None:
        track = SubtitleTrack(
            project_id=job.project_id,
            episode_id=job.episode_id,
            track_type="dialogue",
            language=options.language or "zh",
            label="Lời thoại (ASR)",
            is_visible_default=True,
            source_kind="asr",
        )
        db.add(track)
        db.flush()
    else:
        # Remove previous non-manually-edited entries for idempotent rerun
        db.execute(
            delete(SubtitleEntry).where(
                SubtitleEntry.track_id == track.id,
                SubtitleEntry.status != "edited",
            )
        )

    seg_by_index = {s.segment_index: s.id for s in ordered_segs}
    for order_idx, item in enumerate(reconciled):
        db.add(
            SubtitleEntry(
                track_id=track.id,
                segment_id=seg_by_index.get(item.chunk_index),
                start_ms=item.start_ms,
                end_ms=item.end_ms,
                source_text=item.text,
                translated_text=None,
                source_type="audio",
                confidence=item.confidence,
                status="pending",
                flags=item.flags,
                extra_metadata={
                    **item.metadata,
                    "avg_logprob": item.avg_logprob,
                    "no_speech_prob": item.no_speech_prob,
                    "job_id": str(job.id),
                },
                order_index=order_idx,
                version=1,
            )
        )

    if job.episode_id is not None:
        ep = db.get(Episode, job.episode_id)
        if ep is not None:
            ep.status = "ready_for_translation"

    job.status = "completed"
    job.progress_percent = 100.0
    job.current_stage = "completed"
    job.completed_at = datetime.now(UTC)
    _add_event(
        db,
        job.id,
        "job_completed",
        f"ASR completed with {len(reconciled)} entries.",
        stage="completed",
        progress=100.0,
        payload={"entry_count": len(reconciled), "track_id": str(track.id)},
    )
    db.commit()
    return {
        "status": "completed",
        "entries": len(reconciled),
        "executed_chunks": executed_chunks,
        "skipped_chunks": skipped_chunks,
        "track_id": str(track.id),
    }


@celery_app.task(name="worker.asr.run_episode")
def run_asr_episode_task(job_id: str) -> dict[str, Any]:
    db = _make_session()
    try:
        return run_asr_job_core(db, uuid.UUID(job_id), use_gpu_lock=True)
    except Exception as exc:
        job = db.get(ProcessingJob, uuid.UUID(job_id))
        if job is not None:
            job.status = "failed"
            job.error_code = "ASR_ERROR"
            job.error_message = str(exc)[:1000]
            _add_event(db, job.id, "job_failed", f"ASR failed: {exc}")
            db.commit()
        raise
    finally:
        db.close()
