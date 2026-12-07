from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import Clip, PostMetadata, Project, SubtitleEntry, SubtitleTrack
from app.schemas.publishing import (
    PostMetadataSuggestRequest,
    PostMetadataSuggestResponse,
    PostMetadataUpsert,
)

PLATFORM_HASHTAGS: dict[str, list[str]] = {
    "tiktok": ["#vietsub", "#phimtrung", "#tiktok", "#reviewphim"],
    "youtube_shorts": ["#vietsub", "#shorts", "#youtubeshorts", "#phimtrungquoc"],
    "facebook_reels": ["#vietsub", "#reels", "#facebookreels", "#phimhay"],
    "telegram": ["#vietsub", "#phimtrung", "#telegram"],
    "x": ["#vietsub", "#phimtrung", "#cdrama"],
}


class PostMetadataService:
    def __init__(self, db: Session) -> None:
        self._db = db

    def _get_project(self, project_id: uuid.UUID) -> Project:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError("NOT_FOUND", "Project not found.", status_code=status.HTTP_404_NOT_FOUND)
        return project

    def list_metadata(
        self,
        project_id: uuid.UUID,
        *,
        clip_id: uuid.UUID | None = None,
    ) -> list[PostMetadata]:
        self._get_project(project_id)
        stmt = select(PostMetadata).where(PostMetadata.project_id == project_id)
        if clip_id is not None:
            stmt = stmt.where(PostMetadata.clip_id == clip_id)
        stmt = stmt.order_by(PostMetadata.updated_at.desc())
        return list(self._db.scalars(stmt).all())

    def upsert_metadata(
        self, project_id: uuid.UUID, payload: PostMetadataUpsert
    ) -> PostMetadata:
        self._get_project(project_id)
        if payload.clip_id is not None:
            clip = self._db.get(Clip, payload.clip_id)
            if clip is None or clip.project_id != project_id:
                raise AppError(
                    "NOT_FOUND", "Clip not found in project.", status_code=status.HTTP_404_NOT_FOUND
                )

        existing = self._db.scalar(
            select(PostMetadata).where(
                PostMetadata.project_id == project_id,
                PostMetadata.clip_id == payload.clip_id,
                PostMetadata.platform_label == payload.platform_label,
            )
        )
        if existing is not None:
            existing.title = payload.title.strip()
            existing.description = payload.description.strip()
            existing.hashtags = [h.strip() for h in payload.hashtags if h.strip()]
            existing.status = payload.status
            self._db.commit()
            self._db.refresh(existing)
            return existing

        row = PostMetadata(
            project_id=project_id,
            clip_id=payload.clip_id,
            platform_label=payload.platform_label.strip(),
            title=payload.title.strip(),
            description=payload.description.strip(),
            hashtags=[h.strip() for h in payload.hashtags if h.strip()],
            status=payload.status,
        )
        self._db.add(row)
        self._db.commit()
        self._db.refresh(row)
        return row

    def suggest_metadata(
        self, project_id: uuid.UUID, payload: PostMetadataSuggestRequest
    ) -> PostMetadataSuggestResponse:
        project = self._get_project(project_id)
        clip: Clip | None = None
        if payload.clip_id is not None:
            clip = self._db.get(Clip, payload.clip_id)
            if clip is None or clip.project_id != project_id:
                raise AppError(
                    "NOT_FOUND", "Clip not found in project.", status_code=status.HTTP_404_NOT_FOUND
                )

        track_stmt = select(SubtitleTrack.id).where(SubtitleTrack.project_id == project_id)
        if clip is not None:
            track_stmt = track_stmt.where(SubtitleTrack.episode_id == clip.episode_id)
        elif payload.episode_id is not None:
            track_stmt = track_stmt.where(SubtitleTrack.episode_id == payload.episode_id)
        track_ids = list(self._db.scalars(track_stmt).all())

        lines: list[str] = []
        if track_ids:
            entry_stmt = (
                select(SubtitleEntry)
                .where(
                    SubtitleEntry.track_id.in_(track_ids),
                    SubtitleEntry.deleted_at.is_(None),
                    SubtitleEntry.status != "ignored",
                )
                .order_by(SubtitleEntry.start_ms.asc())
            )
            for entry in self._db.scalars(entry_stmt).all():
                if clip is not None and (
                    entry.end_ms <= clip.start_ms or entry.start_ms >= clip.end_ms
                ):
                    continue
                txt = (entry.translated_text or "").strip() or (entry.source_text or "").strip()
                if txt:
                    lines.append(txt)
                if len(lines) >= 6:
                    break

        clip_label = (clip.title or clip.name) if clip else project.name
        title = f"{project.series_title or project.name} - {clip_label}"[:250]
        if lines:
            excerpt = " ".join(lines[:3])
            description = f"{clip_label}\n\n\"{excerpt}\"\n\nPhụ đề tiếng Việt (Vietsub)."
        else:
            description = f"{clip_label} — Phụ đề tiếng Việt (Vietsub)."

        platform_key = payload.platform_label.lower().replace(" ", "_")
        hashtags = list(
            PLATFORM_HASHTAGS.get(platform_key, ["#vietsub", "#phimtrungquoc", "#video"])
        )
        return PostMetadataSuggestResponse(
            platform_label=payload.platform_label,
            title=title,
            description=description,
            hashtags=hashtags,
            used_llm=False,
        )
