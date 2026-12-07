from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import (
    Clip,
    Episode,
    ExportJob,
    ProcessingJob,
    Project,
    SubtitleEntry,
    SubtitleTrack,
)
from app.schemas.series import (
    EpisodeStatusSummary,
    SeriesImportFolderRequest,
    SeriesStatusResponse,
)
from app.services.media import MediaService

_NAT_SPLIT_RE = re.compile(r"(\d+)")


def natural_sort_key(text: str) -> list[tuple[int, int | str]]:
    """Sort strings with embedded numbers in natural human order (ep2 < ep10)."""
    parts = _NAT_SPLIT_RE.split(text.casefold())
    key: list[tuple[int, int | str]] = []
    for part in parts:
        if not part:
            continue
        if part.isdigit():
            key.append((0, int(part)))
        else:
            key.append((1, part))
    return key


class SeriesService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings

    def _get_project(self, project_id: uuid.UUID) -> Project:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError("NOT_FOUND", "Project not found.", status_code=status.HTTP_404_NOT_FOUND)
        return project

    def _validate_allowed_folder(self, raw_folder: str) -> Path:
        allowed_roots = self._settings.allowed_import_roots_list
        if not allowed_roots:
            raise AppError(
                "PATH_NOT_ALLOWED",
                "Local import roots are not configured (ALLOWED_IMPORT_ROOTS is empty).",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        candidate = Path(raw_folder).resolve()
        if not candidate.is_dir():
            raise AppError(
                "NOT_FOUND", "Folder not found.", status_code=status.HTTP_404_NOT_FOUND
            )
        for root in allowed_roots:
            try:
                candidate.relative_to(root)
                return candidate
            except ValueError:
                continue
        raise AppError(
            "PATH_NOT_ALLOWED",
            "Folder is outside configured ALLOWED_IMPORT_ROOTS.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    def import_folder(
        self, project_id: uuid.UUID, req: SeriesImportFolderRequest
    ) -> tuple[list[Episode], int]:
        project = self._get_project(project_id)
        folder = self._validate_allowed_folder(req.folder_path)
        exts = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in req.file_extensions}
        files = sorted(
            [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in exts],
            key=lambda p: natural_sort_key(p.name),
        )
        if not files:
            raise AppError(
                "VALIDATION_ERROR",
                "No supported video files found in folder.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        existing_eps = list(
            self._db.scalars(
                select(Episode)
                .where(Episode.project_id == project_id)
                .order_by(Episode.episode_index.asc())
            ).all()
        )
        if len(files) > 1 or len(existing_eps) > 1:
            project.kind = "series"

        media_svc = MediaService(self._db, self._settings)
        imported_count = 0
        next_index = (max((e.episode_index for e in existing_eps), default=-1)) + 1

        # Reuse single empty placeholder episode if project was freshly created
        placeholder_ep: Episode | None = None
        if len(existing_eps) == 1 and existing_eps[0].source_media_id is None:
            placeholder_ep = existing_eps[0]

        for idx, file_path in enumerate(files):
            if idx == 0 and placeholder_ep is not None:
                ep = placeholder_ep
                ep.label = file_path.stem
            else:
                ep = Episode(
                    project_id=project_id,
                    episode_index=next_index,
                    label=file_path.stem,
                    status="pending_media",
                )
                next_index += 1
                self._db.add(ep)
                self._db.flush()

            media_svc.import_local_media(
                project_id,
                local_path=str(file_path),
                episode_id=ep.id,
            )
            imported_count += 1

        self._db.commit()
        updated_eps = list(
            self._db.scalars(
                select(Episode)
                .where(Episode.project_id == project_id)
                .order_by(Episode.episode_index.asc())
            ).all()
        )
        return updated_eps, imported_count

    def reorder_episodes(
        self, project_id: uuid.UUID, episode_ids: list[uuid.UUID]
    ) -> list[Episode]:
        self._get_project(project_id)
        eps = list(
            self._db.scalars(
                select(Episode)
                .where(Episode.project_id == project_id)
                .order_by(Episode.episode_index.asc())
            ).all()
        )
        by_id = {ep.id: ep for ep in eps}
        if set(episode_ids) != set(by_id.keys()) or len(episode_ids) != len(by_id):
            raise AppError(
                "VALIDATION_ERROR",
                "episode_ids must contain every episode in the project exactly once.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        # Two-pass update avoids uq_episodes_project_index collision during swaps
        for idx, eid in enumerate(episode_ids):
            by_id[eid].episode_index = -(idx + 1)
        self._db.flush()
        for idx, eid in enumerate(episode_ids):
            by_id[eid].episode_index = idx
        self._db.commit()
        return [by_id[eid] for eid in episode_ids]

    def update_episode(self, episode_id: uuid.UUID, label: str | None) -> Episode:
        ep = self._db.get(Episode, episode_id)
        if ep is None:
            raise AppError(
                "NOT_FOUND", "Episode not found.", status_code=status.HTTP_404_NOT_FOUND
            )
        if label is not None:
            ep.label = label.strip()
        self._db.commit()
        self._db.refresh(ep)
        return ep

    def get_series_status(self, project_id: uuid.UUID) -> SeriesStatusResponse:
        project = self._get_project(project_id)
        episodes = list(
            self._db.scalars(
                select(Episode)
                .where(Episode.project_id == project_id)
                .order_by(Episode.episode_index.asc())
            ).all()
        )

        # Aggregate subtitle counts per episode
        sub_rows = self._db.execute(
            select(SubtitleTrack.episode_id, func.count(SubtitleEntry.id))
            .join(SubtitleEntry, SubtitleEntry.track_id == SubtitleTrack.id)
            .where(
                SubtitleTrack.project_id == project_id,
                SubtitleEntry.deleted_at.is_(None),
            )
            .group_by(SubtitleTrack.episode_id)
        ).all()
        sub_count_by_ep = {ep_id: int(cnt) for ep_id, cnt in sub_rows if ep_id is not None}

        # Aggregate clip counts per episode
        clips = list(
            self._db.scalars(select(Clip).where(Clip.project_id == project_id)).all()
        )
        exported_clip_ids = set(
            self._db.scalars(
                select(ExportJob.clip_id).where(
                    ExportJob.project_id == project_id,
                    ExportJob.status == "completed",
                    ExportJob.clip_id.is_not(None),
                )
            ).all()
        )

        # Active processing jobs per episode
        job_rows = self._db.execute(
            select(ProcessingJob.episode_id, func.count(ProcessingJob.id))
            .where(
                ProcessingJob.project_id == project_id,
                ProcessingJob.status.in_(["queued", "running"]),
            )
            .group_by(ProcessingJob.episode_id)
        ).all()
        active_jobs_by_ep = {ep_id: int(cnt) for ep_id, cnt in job_rows if ep_id is not None}

        ep_summaries: list[EpisodeStatusSummary] = []
        for ep in episodes:
            ep_clips = [c for c in clips if c.episode_id == ep.id]
            ep_approved = sum(1 for c in ep_clips if c.review_status == "approved")
            ep_exported = sum(1 for c in ep_clips if c.id in exported_clip_ids)
            ep_summaries.append(
                EpisodeStatusSummary(
                    id=ep.id,
                    episode_index=ep.episode_index,
                    label=ep.label,
                    duration_ms=ep.duration_ms,
                    status=ep.status,
                    subtitle_entry_count=sub_count_by_ep.get(ep.id, 0),
                    clip_count=len(ep_clips),
                    approved_clip_count=ep_approved,
                    exported_clip_count=ep_exported,
                    active_jobs=active_jobs_by_ep.get(ep.id, 0),
                )
            )

        return SeriesStatusResponse(
            project_id=project.id,
            kind=project.kind,
            series_title=project.series_title,
            total_episodes=len(episodes),
            total_clips=len(clips),
            approved_clips=sum(1 for c in clips if c.review_status == "approved"),
            exported_clips=sum(1 for c in clips if c.id in exported_clip_ids),
            episodes=ep_summaries,
        )
