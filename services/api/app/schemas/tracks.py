from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SubtitleTrackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    episode_id: uuid.UUID | None
    track_type: str
    language: str
    label: str
    is_visible_default: bool
    source_kind: str
    created_at: datetime
    updated_at: datetime


class SubtitleTrackListResponse(BaseModel):
    items: list[SubtitleTrackResponse]
    total: int


class SubtitleEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    track_id: uuid.UUID
    segment_id: uuid.UUID | None
    start_ms: int
    end_ms: int
    source_text: str | None
    translated_text: str | None
    source_type: str
    confidence: float | None
    speaker_id: str | None
    status: str
    bounding_box: dict[str, Any] | None
    flags: list[str]
    extra_metadata: dict[str, Any] = Field(serialization_alias="metadata")
    order_index: int
    version: int
    created_at: datetime
    updated_at: datetime


class SubtitleEntryListResponse(BaseModel):
    items: list[SubtitleEntryResponse]
    next_cursor: str | None = None
    total: int
