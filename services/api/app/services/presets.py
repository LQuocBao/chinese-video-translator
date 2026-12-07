from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import ExportPreset, StylePreset
from app.schemas.publishing import (
    ExportPresetCreate,
    ExportPresetUpdate,
    StylePresetCreate,
    StylePresetUpdate,
)
from app.services.preset_seeder import ensure_builtin_presets


class PresetService:
    def __init__(self, db: Session) -> None:
        self._db = db

    # ── Export Presets ───────────────────────────────────────────────
    def list_export_presets(self) -> list[ExportPreset]:
        ensure_builtin_presets(self._db)
        return list(
            self._db.scalars(
                select(ExportPreset).order_by(ExportPreset.scope.asc(), ExportPreset.name.asc())
            ).all()
        )

    def create_export_preset(self, payload: ExportPresetCreate) -> ExportPreset:
        row = ExportPreset(
            name=payload.name.strip(),
            scope="user",
            settings=payload.settings,
            source_note=payload.source_note,
        )
        self._db.add(row)
        self._db.commit()
        self._db.refresh(row)
        return row

    def update_export_preset(
        self, preset_id: uuid.UUID, payload: ExportPresetUpdate
    ) -> ExportPreset:
        row = self._db.get(ExportPreset, preset_id)
        if row is None:
            raise AppError(
                "NOT_FOUND", "Export preset not found.", status_code=status.HTTP_404_NOT_FOUND
            )
        if row.scope == "builtin":
            raise AppError(
                "FORBIDDEN",
                "Built-in export presets are read-only; duplicate to edit.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if payload.name is not None:
            row.name = payload.name.strip()
        if payload.settings is not None:
            row.settings = payload.settings
        if payload.source_note is not None:
            row.source_note = payload.source_note
        self._db.commit()
        self._db.refresh(row)
        return row

    def delete_export_preset(self, preset_id: uuid.UUID) -> None:
        row = self._db.get(ExportPreset, preset_id)
        if row is None:
            raise AppError(
                "NOT_FOUND", "Export preset not found.", status_code=status.HTTP_404_NOT_FOUND
            )
        if row.scope == "builtin":
            raise AppError(
                "FORBIDDEN",
                "Built-in export presets cannot be deleted.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        self._db.delete(row)
        self._db.commit()

    # ── Style Presets ────────────────────────────────────────────────
    def list_style_presets(self) -> list[StylePreset]:
        ensure_builtin_presets(self._db)
        return list(
            self._db.scalars(
                select(StylePreset).order_by(StylePreset.scope.asc(), StylePreset.name.asc())
            ).all()
        )

    def create_style_preset(self, payload: StylePresetCreate) -> StylePreset:
        row = StylePreset(
            name=payload.name.strip(),
            scope="user",
            orientation_hint=payload.orientation_hint,
            settings=payload.settings.model_dump(),
        )
        self._db.add(row)
        self._db.commit()
        self._db.refresh(row)
        return row

    def update_style_preset(
        self, preset_id: uuid.UUID, payload: StylePresetUpdate
    ) -> StylePreset:
        row = self._db.get(StylePreset, preset_id)
        if row is None:
            raise AppError(
                "NOT_FOUND", "Style preset not found.", status_code=status.HTTP_404_NOT_FOUND
            )
        if row.scope == "builtin":
            raise AppError(
                "FORBIDDEN",
                "Built-in style presets are read-only; duplicate to edit.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if payload.name is not None:
            row.name = payload.name.strip()
        if payload.orientation_hint is not None:
            row.orientation_hint = payload.orientation_hint
        if payload.settings is not None:
            row.settings = payload.settings.model_dump()
        self._db.commit()
        self._db.refresh(row)
        return row

    def delete_style_preset(self, preset_id: uuid.UUID) -> None:
        row = self._db.get(StylePreset, preset_id)
        if row is None:
            raise AppError(
                "NOT_FOUND", "Style preset not found.", status_code=status.HTTP_404_NOT_FOUND
            )
        if row.scope == "builtin":
            raise AppError(
                "FORBIDDEN",
                "Built-in style presets cannot be deleted.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        self._db.delete(row)
        self._db.commit()
