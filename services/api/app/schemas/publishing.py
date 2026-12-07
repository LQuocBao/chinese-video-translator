from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.export import (
    BurnMode,
    ExportContainer,
    ExportJobResponse,
    OriginalSubtitleMode,
    RegionMaskInput,
    SubtitleStyleInput,
)

ClipReviewStatus = Literal["proposed", "approved", "rejected"]
PostStatus = Literal["draft", "ready", "published"]


class ClipCreate(BaseModel):
    episode_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=255)
    title: str | None = Field(default=None, max_length=255)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    review_status: ClipReviewStatus = "proposed"
    notes: str | None = Field(default=None, max_length=2000)
    cover_regions: list[RegionMaskInput] = Field(default_factory=list)
    auto_snap_subtitles: bool = False


class ClipUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    title: str | None = Field(default=None, max_length=255)
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, gt=0)
    review_status: ClipReviewStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)
    cover_regions: list[RegionMaskInput] | None = None
    style_override: SubtitleStyleInput | None = None
    auto_snap_subtitles: bool = False


class ClipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    episode_id: uuid.UUID
    name: str
    title: str | None
    start_ms: int
    end_ms: int
    padding_start_ms: int
    padding_end_ms: int
    order_index: int
    part_index: int
    source: str
    review_status: str
    boundary_info: dict[str, Any]
    flags: list[str]
    extra_metadata: dict[str, Any]
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ExportPresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    settings: dict[str, Any] = Field(default_factory=dict)
    source_note: str | None = Field(default=None, max_length=2000)


class ExportPresetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    settings: dict[str, Any] | None = None
    source_note: str | None = Field(default=None, max_length=2000)


class ExportPresetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    scope: str
    settings: dict[str, Any]
    source_note: str | None
    verified_on: date | None
    created_at: datetime
    updated_at: datetime


class StylePresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    orientation_hint: str | None = Field(default="all", max_length=32)
    settings: SubtitleStyleInput = Field(default_factory=SubtitleStyleInput)


class StylePresetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    orientation_hint: str | None = Field(default=None, max_length=32)
    settings: SubtitleStyleInput | None = None


class StylePresetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    scope: str
    orientation_hint: str | None
    settings: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ExportValidationRequest(BaseModel):
    clip_ids: list[uuid.UUID] = Field(default_factory=list)
    episode_id: uuid.UUID | None = None
    selected_track_ids: list[uuid.UUID] = Field(min_length=1)
    preset_id: uuid.UUID | None = None
    burn_mode: BurnMode = "hard"
    original_subtitle_mode: OriginalSubtitleMode = "keep"
    region_masks: list[RegionMaskInput] = Field(default_factory=list)
    style_settings: SubtitleStyleInput = Field(default_factory=SubtitleStyleInput)


class ExportValidationItem(BaseModel):
    code: str
    severity: Literal["blocker", "warning"]
    message: str
    clip_id: uuid.UUID | None = None
    acknowledgable: bool = True


class ExportValidationResponse(BaseModel):
    valid: bool
    blockers: list[ExportValidationItem]
    warnings: list[ExportValidationItem]


class BatchExportRequest(BaseModel):
    clip_ids: list[uuid.UUID] = Field(min_length=1)
    selected_track_ids: list[uuid.UUID] = Field(min_length=1)
    preset_id: uuid.UUID | None = None
    container: ExportContainer = "mp4"
    burn_mode: BurnMode = "hard"
    original_subtitle_mode: OriginalSubtitleMode = "keep"
    region_masks: list[RegionMaskInput] = Field(default_factory=list)
    style_settings: SubtitleStyleInput = Field(default_factory=SubtitleStyleInput)
    use_nvenc: bool = True
    crf: int = Field(default=20, ge=12, le=32)
    audio_stream_index: int | None = Field(default=None, ge=0)
    validation_ack: dict[str, Any] = Field(default_factory=dict)
    burn_part_label: bool = False
    skip_completed: bool = False


class BatchExportResponse(BaseModel):
    batch_id: uuid.UUID
    jobs: list[ExportJobResponse]


class BatchExportStatusResponse(BaseModel):
    batch_id: uuid.UUID
    total: int
    completed: int
    failed: int
    running: int
    queued: int
    jobs: list[ExportJobResponse]


class PostMetadataUpsert(BaseModel):
    clip_id: uuid.UUID | None = None
    platform_label: str = Field(min_length=1, max_length=64)
    title: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=5000)
    hashtags: list[str] = Field(default_factory=list)
    status: PostStatus = "draft"


class PostMetadataResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    clip_id: uuid.UUID | None
    platform_label: str
    title: str
    description: str
    hashtags: list[str]
    status: str
    created_at: datetime
    updated_at: datetime


class PostMetadataSuggestRequest(BaseModel):
    clip_id: uuid.UUID | None = None
    episode_id: uuid.UUID | None = None
    platform_label: str = Field(default="tiktok", max_length=64)
    provider: str | None = Field(default=None, max_length=64)


class PostMetadataSuggestResponse(BaseModel):
    platform_label: str
    title: str
    description: str
    hashtags: list[str]
    used_llm: bool
