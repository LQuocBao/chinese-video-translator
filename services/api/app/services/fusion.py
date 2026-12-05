from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import FusionMatch, Project, SubtitleEntry, SubtitleTrack
from app.providers.fusion.matcher import FusionEntryInput, compute_fusion_matches
from app.schemas.ocr_fusion import FusionMatchUpdateRequest, FusionRunRequest


class FusionService:
    def __init__(self, db: Session) -> None:
        self._db = db

    def run_fusion(
        self,
        project_id: uuid.UUID,
        request: FusionRunRequest,
    ) -> list[FusionMatch]:
        if self._db.get(Project, project_id) is None:
            raise AppError(
                "NOT_FOUND",
                "Project not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        track_stmt = select(SubtitleTrack).where(SubtitleTrack.project_id == project_id)
        if request.episode_id is not None:
            track_stmt = track_stmt.where(SubtitleTrack.episode_id == request.episode_id)
        tracks = list(self._db.scalars(track_stmt).all())

        dialogue_track_ids = [t.id for t in tracks if t.track_type == "dialogue"]
        ocr_track_ids = [t.id for t in tracks if t.track_type == "on_screen_text"]

        audio_entries: list[FusionEntryInput] = []
        if dialogue_track_ids:
            rows = self._db.scalars(
                select(SubtitleEntry).where(
                    SubtitleEntry.track_id.in_(dialogue_track_ids),
                    SubtitleEntry.deleted_at.is_(None),
                )
            ).all()
            audio_entries = [
                FusionEntryInput(
                    entry_id=str(e.id),
                    start_ms=e.start_ms,
                    end_ms=e.end_ms,
                    text=e.source_text or "",
                )
                for e in rows
            ]

        ocr_entries: list[FusionEntryInput] = []
        if ocr_track_ids:
            rows = self._db.scalars(
                select(SubtitleEntry).where(
                    SubtitleEntry.track_id.in_(ocr_track_ids),
                    SubtitleEntry.deleted_at.is_(None),
                )
            ).all()
            ocr_entries = [
                FusionEntryInput(
                    entry_id=str(e.id),
                    start_ms=e.start_ms,
                    end_ms=e.end_ms,
                    text=e.source_text or "",
                )
                for e in rows
            ]

        suggestions = compute_fusion_matches(
            audio_entries,
            ocr_entries,
            time_tolerance_ms=request.time_tolerance_ms,
            duplicate_threshold=request.duplicate_threshold,
            related_threshold=request.related_threshold,
        )

        # Idempotent rerun: clear only unreviewed matches; never delete ASR/OCR entries.
        self._db.execute(
            delete(FusionMatch).where(
                FusionMatch.project_id == project_id,
                FusionMatch.reviewed_by_user.is_(False),
            )
        )
        existing_reviewed_pairs = {
            (str(m.audio_entry_id), str(m.ocr_entry_id))
            for m in self._db.scalars(
                select(FusionMatch).where(
                    FusionMatch.project_id == project_id,
                    FusionMatch.reviewed_by_user.is_(True),
                )
            ).all()
        }

        created: list[FusionMatch] = []
        for s in suggestions:
            if (s.audio_entry_id, s.ocr_entry_id) in existing_reviewed_pairs:
                continue
            match = FusionMatch(
                project_id=project_id,
                audio_entry_id=uuid.UUID(s.audio_entry_id),
                ocr_entry_id=uuid.UUID(s.ocr_entry_id),
                relation=s.relation,
                similarity_score=s.similarity_score,
                reviewed_by_user=False,
            )
            self._db.add(match)
            created.append(match)

        self._db.commit()
        return self.list_matches(project_id)

    def list_matches(self, project_id: uuid.UUID) -> list[FusionMatch]:
        if self._db.get(Project, project_id) is None:
            raise AppError(
                "NOT_FOUND",
                "Project not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        stmt = (
            select(FusionMatch)
            .where(FusionMatch.project_id == project_id)
            .order_by(FusionMatch.created_at.asc())
        )
        return list(self._db.scalars(stmt).all())

    def review_match(
        self,
        match_id: uuid.UUID,
        payload: FusionMatchUpdateRequest,
    ) -> FusionMatch:
        match = self._db.get(FusionMatch, match_id)
        if match is None:
            raise AppError(
                "NOT_FOUND",
                "Fusion match not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        match.relation = payload.relation
        match.reviewed_by_user = payload.reviewed_by_user
        self._db.commit()
        self._db.refresh(match)
        return match
