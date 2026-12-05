from __future__ import annotations

import uuid
from typing import Any

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import Episode, JobEvent, MediaFile, ProcessingJob, Project
from app.providers.execution.base import ExecutionBackend
from app.providers.media.ffmpeg import check_disk_preflight
from app.schemas.jobs import ASRJobRequest
from app.schemas.ocr_fusion import OCRJobRequest


class JobService:
    def __init__(
        self,
        db: Session,
        settings: Settings,
        execution: ExecutionBackend,
    ) -> None:
        self._db = db
        self._settings = settings
        self._execution = execution

    def _append_event(
        self,
        job_id: uuid.UUID,
        event_type: str,
        message: str,
        *,
        stage: str | None = None,
        progress_percent: float | None = None,
        payload: dict[str, Any] | None = None,
    ) -> JobEvent:
        max_seq = self._db.scalar(
            select(func.coalesce(func.max(JobEvent.seq), 0)).where(JobEvent.job_id == job_id)
        )
        ev = JobEvent(
            job_id=job_id,
            seq=int(max_seq or 0) + 1,
            event_type=event_type,
            stage=stage,
            progress_percent=progress_percent,
            message=message,
            payload=payload or {},
        )
        self._db.add(ev)
        return ev

    def enqueue_media_job(
        self,
        *,
        media: MediaFile,
        job_type: str,
        task_name: str,
        job_settings: dict[str, Any] | None = None,
    ) -> ProcessingJob:
        check_disk_preflight(self._settings.data_root_dir, self._settings.min_free_disk_mb)
        settings_payload = {"media_id": str(media.id), **(job_settings or {})}
        job = ProcessingJob(
            project_id=media.project_id,
            episode_id=media.episode_id,
            job_type=job_type,
            status="queued",
            progress_percent=0.0,
            current_stage="queued",
            settings=settings_payload,
        )
        self._db.add(job)
        self._db.flush()

        task_id = self._execution.enqueue(
            task_name,
            kwargs={"job_id": str(job.id)},
            queue="media",
        )
        job.settings = {**job.settings, "backend_task_id": task_id}
        self._append_event(
            job.id,
            "job_queued",
            f"Queued {job_type} job.",
            stage="queued",
            progress_percent=0.0,
            payload={"task_id": task_id},
        )
        self._db.commit()
        self._db.refresh(job)
        return job

    def enqueue_asr_jobs(
        self,
        project_id: uuid.UUID,
        request: ASRJobRequest,
    ) -> list[ProcessingJob]:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError(
                "NOT_FOUND",
                "Project not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        check_disk_preflight(self._settings.data_root_dir, self._settings.min_free_disk_mb)

        stmt = (
            select(Episode)
            .where(Episode.project_id == project_id)
            .order_by(Episode.episode_index.asc())
        )
        if request.episode_ids:
            stmt = stmt.where(Episode.id.in_(request.episode_ids))
        episodes = list(self._db.scalars(stmt).all())
        if not episodes:
            raise AppError(
                "VALIDATION_ERROR",
                "No episodes found for ASR.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        jobs: list[ProcessingJob] = []
        for ep in episodes:
            if ep.source_media_id is None:
                raise AppError(
                    "VALIDATION_ERROR",
                    f"Episode {ep.episode_index} ({ep.label}) has no source media imported.",
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
            cfg = {
                "episode_id": str(ep.id),
                "source_media_id": str(ep.source_media_id),
                "audio_stream_index": request.audio_stream_index,
                "language": request.language,
                "model_name": request.model_name or self._settings.asr_model_default,
                "compute_type": request.compute_type or self._settings.asr_compute_type,
                "vad_filter": request.vad_filter,
                "condition_on_previous_text": request.condition_on_previous_text,
                "initial_prompt": request.initial_prompt,
                "opencc_mode": request.opencc_mode,
                "chunk_ms": request.chunk_ms,
                "overlap_ms": request.overlap_ms,
            }
            job = ProcessingJob(
                project_id=project_id,
                episode_id=ep.id,
                job_type="asr",
                status="queued",
                progress_percent=0.0,
                current_stage="queued",
                settings=cfg,
            )
            self._db.add(job)
            self._db.flush()

            task_id = self._execution.enqueue(
                "worker.asr.run_episode",
                kwargs={"job_id": str(job.id)},
                queue="asr",
            )
            job.settings = {**job.settings, "backend_task_id": task_id}
            self._append_event(
                job.id,
                "job_queued",
                f"Queued ASR job for episode {ep.episode_index}.",
                stage="queued",
                progress_percent=0.0,
                payload={"task_id": task_id, "episode_id": str(ep.id)},
            )
            jobs.append(job)

        self._db.commit()
        for job in jobs:
            self._db.refresh(job)
        return jobs

    def enqueue_ocr_jobs(
        self,
        project_id: uuid.UUID,
        request: OCRJobRequest,
    ) -> list[ProcessingJob]:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError(
                "NOT_FOUND",
                "Project not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        check_disk_preflight(self._settings.data_root_dir, self._settings.min_free_disk_mb)

        stmt = (
            select(Episode)
            .where(Episode.project_id == project_id)
            .order_by(Episode.episode_index.asc())
        )
        if request.episode_ids:
            stmt = stmt.where(Episode.id.in_(request.episode_ids))
        episodes = list(self._db.scalars(stmt).all())
        if not episodes:
            raise AppError(
                "VALIDATION_ERROR",
                "No episodes found for OCR.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        jobs: list[ProcessingJob] = []
        for ep in episodes:
            if ep.source_media_id is None:
                raise AppError(
                    "VALIDATION_ERROR",
                    f"Episode {ep.episode_index} ({ep.label}) has no source media imported.",
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
            cfg = {
                "episode_id": str(ep.id),
                "source_media_id": str(ep.source_media_id),
                "profile": request.profile,
                "roi_mode": request.roi_mode,
                "custom_roi": request.custom_roi.model_dump() if request.custom_roi else None,
                "min_confidence": request.min_confidence,
                "language": request.language,
                "segment_ms": request.segment_ms,
            }
            job = ProcessingJob(
                project_id=project_id,
                episode_id=ep.id,
                job_type="ocr",
                status="queued",
                progress_percent=0.0,
                current_stage="queued",
                settings=cfg,
            )
            self._db.add(job)
            self._db.flush()

            task_id = self._execution.enqueue(
                "worker.ocr.run_episode",
                kwargs={"job_id": str(job.id)},
                queue="ocr",
            )
            job.settings = {**job.settings, "backend_task_id": task_id}
            self._append_event(
                job.id,
                "job_queued",
                f"Queued OCR job for episode {ep.episode_index}.",
                stage="queued",
                progress_percent=0.0,
                payload={"task_id": task_id, "episode_id": str(ep.id)},
            )
            jobs.append(job)

        self._db.commit()
        for job in jobs:
            self._db.refresh(job)
        return jobs

    def get_job(self, job_id: uuid.UUID) -> ProcessingJob:
        job = self._db.get(ProcessingJob, job_id)
        if job is None:
            raise AppError(
                "NOT_FOUND",
                "Job not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return job

    def list_events(self, job_id: uuid.UUID, *, after_seq: int = 0) -> list[JobEvent]:
        self.get_job(job_id)
        stmt = (
            select(JobEvent)
            .where(JobEvent.job_id == job_id, JobEvent.seq > after_seq)
            .order_by(JobEvent.seq.asc())
        )
        return list(self._db.scalars(stmt).all())

    def cancel_job(self, job_id: uuid.UUID) -> ProcessingJob:
        job = self.get_job(job_id)
        if job.status in ("completed", "cancelled"):
            return job
        job.status = "cancelling"
        task_id = job.settings.get("backend_task_id")
        if isinstance(task_id, str) and task_id:
            self._execution.cancel(task_id)
        self._append_event(job.id, "job_cancel_requested", "Cancellation requested by user.")
        self._db.commit()
        self._db.refresh(job)
        return job

    def retry_job(self, job_id: uuid.UUID) -> ProcessingJob:
        job = self.get_job(job_id)
        if job.status not in ("failed", "cancelled"):
            raise AppError(
                "VALIDATION_ERROR",
                f"Job in status '{job.status}' cannot be retried.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        task_map = {
            "analyze": ("worker.media.analyze", "media"),
            "proxy": ("worker.media.generate_proxy", "media"),
            "asr": ("worker.asr.run_episode", "asr"),
            "ocr": ("worker.ocr.run_episode", "ocr"),
        }
        if job.job_type not in task_map:
            raise AppError(
                "VALIDATION_ERROR",
                f"Unsupported retry for job type '{job.job_type}'.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        task_name, queue = task_map[job.job_type]
        job.status = "queued"
        job.error_code = None
        job.error_message = None
        job.retry_count += 1
        task_id = self._execution.enqueue(task_name, kwargs={"job_id": str(job.id)}, queue=queue)
        job.settings = {**job.settings, "backend_task_id": task_id}
        self._append_event(
            job.id,
            "job_retried",
            f"Retried {job.job_type} job (attempt #{job.retry_count}).",
            payload={"task_id": task_id},
        )
        self._db.commit()
        self._db.refresh(job)
        return job
