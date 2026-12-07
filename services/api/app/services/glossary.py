from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import Character, GlossaryTerm, Project, SubtitleEntry, SubtitleTrack
from app.schemas.translation import (
    AffectedEntryItem,
    CharacterCreate,
    CharacterUpdate,
    GlossaryTermCreate,
    GlossaryTermUpdate,
)


class GlossaryService:
    def __init__(self, db: Session) -> None:
        self._db = db

    def _ensure_project(self, project_id: uuid.UUID) -> Project:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError("NOT_FOUND", "Project not found.", status_code=status.HTTP_404_NOT_FOUND)
        return project

    def list_terms(self, project_id: uuid.UUID) -> list[GlossaryTerm]:
        self._ensure_project(project_id)
        stmt = (
            select(GlossaryTerm)
            .where((GlossaryTerm.project_id == project_id) | (GlossaryTerm.project_id.is_(None)))
            .order_by(GlossaryTerm.created_at.asc())
        )
        return list(self._db.scalars(stmt).all())

    def create_term(self, project_id: uuid.UUID, payload: GlossaryTermCreate) -> GlossaryTerm:
        self._ensure_project(project_id)
        term = GlossaryTerm(
            project_id=project_id,
            source_term=payload.source_term.strip(),
            target_term=payload.target_term.strip(),
            track_scope=payload.track_scope,
            notes=payload.notes,
            case_sensitive=payload.case_sensitive,
        )
        self._db.add(term)
        self._db.commit()
        self._db.refresh(term)
        return term

    def update_term(
        self,
        project_id: uuid.UUID,
        term_id: uuid.UUID,
        payload: GlossaryTermUpdate,
    ) -> GlossaryTerm:
        self._ensure_project(project_id)
        term = self._db.get(GlossaryTerm, term_id)
        if term is None or (term.project_id is not None and term.project_id != project_id):
            raise AppError(
                "NOT_FOUND",
                "Glossary term not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        for field, val in payload.model_dump(exclude_unset=True).items():
            if isinstance(val, str):
                val = val.strip()
            setattr(term, field, val)
        self._db.commit()
        self._db.refresh(term)
        return term

    def delete_term(self, project_id: uuid.UUID, term_id: uuid.UUID) -> None:
        self._ensure_project(project_id)
        term = self._db.get(GlossaryTerm, term_id)
        if term is None or term.project_id != project_id:
            raise AppError(
                "NOT_FOUND",
                "Glossary term not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        self._db.delete(term)
        self._db.commit()

    def list_term_affected_entries(
        self,
        project_id: uuid.UUID,
        term_id: uuid.UUID,
    ) -> tuple[GlossaryTerm, list[AffectedEntryItem]]:
        """Project-wide find-and-review list when a glossary term changes (never silent rewrite)."""
        self._ensure_project(project_id)
        term = self._db.get(GlossaryTerm, term_id)
        if term is None or (term.project_id is not None and term.project_id != project_id):
            raise AppError(
                "NOT_FOUND",
                "Glossary term not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        rows = self._db.execute(
            select(SubtitleEntry, SubtitleTrack.episode_id)
            .join(SubtitleTrack, SubtitleEntry.track_id == SubtitleTrack.id)
            .where(
                SubtitleTrack.project_id == project_id,
                SubtitleEntry.deleted_at.is_(None),
            )
            .order_by(SubtitleEntry.start_ms.asc())
        ).all()
        needle = term.source_term if term.case_sensitive else term.source_term.lower()
        affected: list[AffectedEntryItem] = []
        for entry, ep_id in rows:
            src = entry.source_text or ""
            haystack = src if term.case_sensitive else src.lower()
            if needle in haystack:
                affected.append(
                    AffectedEntryItem(
                        entry_id=entry.id,
                        track_id=entry.track_id,
                        episode_id=ep_id,
                        start_ms=entry.start_ms,
                        end_ms=entry.end_ms,
                        source_text=entry.source_text,
                        translated_text=entry.translated_text,
                        status=entry.status,
                    )
                )
        return term, affected

    def list_characters(self, project_id: uuid.UUID) -> list[Character]:
        self._ensure_project(project_id)
        stmt = (
            select(Character)
            .where(Character.project_id == project_id)
            .order_by(Character.name_source.asc())
        )
        return list(self._db.scalars(stmt).all())

    def create_character(self, project_id: uuid.UUID, payload: CharacterCreate) -> Character:
        self._ensure_project(project_id)
        char = Character(
            project_id=project_id,
            name_source=payload.name_source.strip(),
            name_translated=payload.name_translated.strip(),
            name_convention=payload.name_convention,
            description=payload.description,
            preferred_pronouns=payload.preferred_pronouns,
            notes=payload.notes,
        )
        self._db.add(char)
        self._db.commit()
        self._db.refresh(char)
        return char

    def update_character(
        self,
        project_id: uuid.UUID,
        character_id: uuid.UUID,
        payload: CharacterUpdate,
    ) -> Character:
        self._ensure_project(project_id)
        char = self._db.get(Character, character_id)
        if char is None or char.project_id != project_id:
            raise AppError(
                "NOT_FOUND",
                "Character not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        for field, val in payload.model_dump(exclude_unset=True).items():
            if isinstance(val, str):
                val = val.strip()
            setattr(char, field, val)
        self._db.commit()
        self._db.refresh(char)
        return char

    def delete_character(self, project_id: uuid.UUID, character_id: uuid.UUID) -> None:
        self._ensure_project(project_id)
        char = self._db.get(Character, character_id)
        if char is None or char.project_id != project_id:
            raise AppError(
                "NOT_FOUND",
                "Character not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        self._db.delete(char)
        self._db.commit()
