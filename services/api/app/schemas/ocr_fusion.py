from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.providers.ocr.base import OCRProfile, ROIMode


class ROIBoxInput(BaseModel):
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(gt=0.0, le=1.0)
    h: float = Field(gt=0.0, le=1.0)


class OCRJobRequest(BaseModel):
    episode_ids: list[uuid.UUID] | None = None
    profile: OCRProfile = "balanced"
    roi_mode: ROIMode = "full_frame"
    custom_roi: ROIBoxInput | None = None
    min_confidence: float = Field(default=0.55, ge=0.0, le=1.0)
    language: str = Field(default="ch", max_length=16)
    segment_ms: int = Field(default=60_000, ge=5_000, le=600_000)


class EmbeddedSubtitleExtractRequest(BaseModel):
    episode_id: uuid.UUID | None = None
    stream_index: int = Field(ge=0)
    label: str | None = Field(default=None, max_length=255)


class RecognitionSummaryResponse(BaseModel):
    project_id: uuid.UUID
    dialogue_entries: int
    ocr_entries: int
    ocr_observations: int
    embedded_or_imported_entries: int
    fusion_matches: int


class FusionRunRequest(BaseModel):
    episode_id: uuid.UUID | None = None
    time_tolerance_ms: int = Field(default=500, ge=0, le=5000)
    duplicate_threshold: float = Field(default=0.72, ge=0.1, le=1.0)
    related_threshold: float = Field(default=0.40, ge=0.1, le=1.0)


class FusionMatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    audio_entry_id: uuid.UUID | None
    ocr_entry_id: uuid.UUID | None
    relation: str
    similarity_score: float | None
    reviewed_by_user: bool
    created_at: datetime


class FusionMatchListResponse(BaseModel):
    items: list[FusionMatchResponse]
    total: int


class FusionMatchUpdateRequest(BaseModel):
    relation: Literal["likely_duplicate", "related", "unrelated", "unreviewed"]
    reviewed_by_user: bool = True
