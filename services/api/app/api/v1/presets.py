from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.publishing import (
    ExportPresetCreate,
    ExportPresetResponse,
    ExportPresetUpdate,
    StylePresetCreate,
    StylePresetResponse,
    StylePresetUpdate,
)
from app.services.presets import PresetService

router = APIRouter(tags=["presets"])


@router.get("/export-presets", response_model=list[ExportPresetResponse])
def list_export_presets(db: Session = Depends(get_db)) -> list[ExportPresetResponse]:
    return [
        ExportPresetResponse.model_validate(r) for r in PresetService(db).list_export_presets()
    ]


@router.post(
    "/export-presets",
    response_model=ExportPresetResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_export_preset(
    payload: ExportPresetCreate,
    db: Session = Depends(get_db),
) -> ExportPresetResponse:
    return ExportPresetResponse.model_validate(PresetService(db).create_export_preset(payload))


@router.patch("/export-presets/{preset_id}", response_model=ExportPresetResponse)
def update_export_preset(
    preset_id: uuid.UUID,
    payload: ExportPresetUpdate,
    db: Session = Depends(get_db),
) -> ExportPresetResponse:
    return ExportPresetResponse.model_validate(
        PresetService(db).update_export_preset(preset_id, payload)
    )


@router.delete("/export-presets/{preset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_export_preset(
    preset_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> Response:
    PresetService(db).delete_export_preset(preset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/style-presets", response_model=list[StylePresetResponse])
def list_style_presets(db: Session = Depends(get_db)) -> list[StylePresetResponse]:
    return [
        StylePresetResponse.model_validate(r) for r in PresetService(db).list_style_presets()
    ]


@router.post(
    "/style-presets",
    response_model=StylePresetResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_style_preset(
    payload: StylePresetCreate,
    db: Session = Depends(get_db),
) -> StylePresetResponse:
    return StylePresetResponse.model_validate(PresetService(db).create_style_preset(payload))


@router.patch("/style-presets/{preset_id}", response_model=StylePresetResponse)
def update_style_preset(
    preset_id: uuid.UUID,
    payload: StylePresetUpdate,
    db: Session = Depends(get_db),
) -> StylePresetResponse:
    return StylePresetResponse.model_validate(
        PresetService(db).update_style_preset(preset_id, payload)
    )


@router.delete("/style-presets/{preset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_style_preset(
    preset_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> Response:
    PresetService(db).delete_style_preset(preset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
