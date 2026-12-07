from __future__ import annotations

import uuid
from typing import Any

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import Clip, Episode, Project, SubtitleEntry, SubtitleTrack
from app.schemas.publishing import ClipCreate, ClipUpdate


class ClipService:
    def __init__(self, db: Session) -> None:
        self._db = db

    def _get_project(self, project_id: uuid.UUID) -> Project:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError("NOT_FOUND", "Project not found.", status_code=status.HTTP_404_NOT_FOUND)
        return project

    def _resolve_episode(self, project_id: uuid.UUID, episode_id: uuid.UUID | None) -> Episode:
        if episode_id is not None:
            ep = self._db.scalar(
                select(Episode).where(Episode.id == episode_id, Episode.project_id == project_id)
            )
            if ep is None:
                raise AppError(
                    "NOT_FOUND", "Episode not found.", status_code=status.HTTP_404_NOT_FOUND
                )
            return ep
        ep = self._db.scalar(
            select(Episode)
            .where(Episode.project_id == project_id)
            .order_by(Episode.episode_index.asc())
        )
        if ep is None:
            raise AppError(
                "NOT_FOUND", "Project has no episodes.", status_code=status.HTTP_404_NOT_FOUND
            )
        return ep

    def _validate_and_optionally_snap_boundaries(
        self,
        *,
        episode_id: uuid.UUID,
        start_ms: int,
        end_ms: int,
        auto_snap: bool,
    ) -> tuple[int, int, dict[str, Any]]:
        if end_ms <= start_ms:
            raise AppError(
                "VALIDATION_ERROR",
                "Clip end_ms must be greater than start_ms.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        track_ids = list(
            self._db.scalars(
                select(SubtitleTrack.id).where(SubtitleTrack.episode_id == episode_id)
            ).all()
        )
        if not track_ids:
            return start_ms, end_ms, {"snapped": False, "cuts_checked": True}

        entries = list(
            self._db.scalars(
                select(SubtitleEntry).where(
                    SubtitleEntry.track_id.in_(track_ids),
                    SubtitleEntry.deleted_at.is_(None),
                    SubtitleEntry.status != "ignored",
                )
            ).all()
        )

        new_start = start_ms
        new_end = end_ms
        snapped_details: list[dict[str, Any]] = []

        for entry in entries:
            if entry.start_ms < new_start < entry.end_ms:
                if not auto_snap:
                    raise AppError(
                        "CLIP_CUTS_SUBTITLE",
                        f"Clip start ({new_start}ms) cuts through subtitle entry "
                        f"[{entry.start_ms}ms..{entry.end_ms}ms].",
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    )
                snapped_details.append(
                    {"edge": "start", "from": new_start, "to": entry.start_ms}
                )
                new_start = entry.start_ms

            if entry.start_ms < new_end < entry.end_ms:
                if not auto_snap:
                    raise AppError(
                        "CLIP_CUTS_SUBTITLE",
                        f"Clip end ({new_end}ms) cuts through subtitle entry "
                        f"[{entry.start_ms}ms..{entry.end_ms}ms].",
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    )
                snapped_details.append(
                    {"edge": "end", "from": new_end, "to": entry.end_ms}
                )
                new_end = entry.end_ms

        return new_start, new_end, {
            "snapped": bool(snapped_details),
            "snaps": snapped_details,
            "cuts_checked": True,
        }

    def list_clips(
        self,
        project_id: uuid.UUID,
        *,
        episode_id: uuid.UUID | None = None,
        review_status: str | None = None,
    ) -> list[Clip]:
        self._get_project(project_id)
        stmt = select(Clip).where(Clip.project_id == project_id)
        if episode_id is not None:
            stmt = stmt.where(Clip.episode_id == episode_id)
        if review_status is not None:
            stmt = stmt.where(Clip.review_status == review_status)
        stmt = stmt.order_by(Clip.order_index.asc(), Clip.start_ms.asc())
        return list(self._db.scalars(stmt).all())

    def create_clip(self, project_id: uuid.UUID, payload: ClipCreate) -> Clip:
        self._get_project(project_id)
        ep = self._resolve_episode(project_id, payload.episode_id)
        if ep.duration_ms is not None and payload.end_ms > ep.duration_ms + 500:
            raise AppError(
                "VALIDATION_ERROR",
                f"Clip end_ms ({payload.end_ms}) exceeds episode duration ({ep.duration_ms}ms).",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        start_ms, end_ms, boundary_info = self._validate_and_optionally_snap_boundaries(
            episode_id=ep.id,
            start_ms=payload.start_ms,
            end_ms=payload.end_ms,
            auto_snap=payload.auto_snap_subtitles,
        )

        max_order = self._db.scalar(
            select(func.coalesce(func.max(Clip.order_index), -1)).where(
                Clip.project_id == project_id
            )
        )
        next_order = int(max_order if max_order is not None else -1) + 1

        extra_meta: dict[str, Any] = {}
        if payload.cover_regions:
            extra_meta["cover_regions"] = [m.model_dump() for m in payload.cover_regions]

        clip = Clip(
            project_id=project_id,
            episode_id=ep.id,
            name=payload.name.strip(),
            title=payload.title.strip() if payload.title else None,
            start_ms=start_ms,
            end_ms=end_ms,
            order_index=next_order,
            part_index=next_order + 1,
            source="manual",
            review_status=payload.review_status,
            boundary_info=boundary_info,
            extra_metadata=extra_meta,
            notes=payload.notes,
        )
        self._db.add(clip)
        self._db.commit()
        self._db.refresh(clip)
        return clip

    def update_clip(self, clip_id: uuid.UUID, payload: ClipUpdate) -> Clip:
        clip = self._db.get(Clip, clip_id)
        if clip is None:
            raise AppError("NOT_FOUND", "Clip not found.", status_code=status.HTTP_404_NOT_FOUND)

        target_start = payload.start_ms if payload.start_ms is not None else clip.start_ms
        target_end = payload.end_ms if payload.end_ms is not None else clip.end_ms
        if payload.start_ms is not None or payload.end_ms is not None:
            target_start, target_end, boundary_info = self._validate_and_optionally_snap_boundaries(
                episode_id=clip.episode_id,
                start_ms=target_start,
                end_ms=target_end,
                auto_snap=payload.auto_snap_subtitles,
            )
            clip.start_ms = target_start
            clip.end_ms = target_end
            clip.boundary_info = boundary_info

        if payload.name is not None:
            clip.name = payload.name.strip()
        if payload.title is not None:
            clip.title = payload.title.strip() or None
        if payload.review_status is not None:
            clip.review_status = payload.review_status
        if payload.notes is not None:
            clip.notes = payload.notes

        meta = dict(clip.extra_metadata or {})
        if payload.cover_regions is not None:
            meta["cover_regions"] = [m.model_dump() for m in payload.cover_regions]
        if payload.style_override is not None:
            meta["style_override"] = payload.style_override.model_dump()
        clip.extra_metadata = meta

        self._db.commit()
        self._db.refresh(clip)
        return clip

    def delete_clip(self, clip_id: uuid.UUID) -> None:
        clip = self._db.get(Clip, clip_id)
        if clip is None:
            raise AppError("NOT_FOUND", "Clip not found.", status_code=status.HTTP_404_NOT_FOUND)
        self._db.delete(clip)
        self._db.commit()
