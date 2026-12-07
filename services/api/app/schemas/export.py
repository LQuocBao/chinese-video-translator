from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ExportFormat = Literal["srt", "ass", "mp4"]
ExportContainer = Literal["mp4", "mkv"]
BurnMode = Literal["hard", "soft_mux"]
OriginalSubtitleMode = Literal["keep", "cover_region", "disable_embedded"]


class RegionMaskInput(BaseModel):
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(gt=0.0, le=1.0)
    h: float = Field(gt=0.0, le=1.0)
    fill: Literal["solid", "blur", "brand_strip"] = "solid"
    color: str = Field(default="black", max_length=32)
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, ge=0)


class SubtitleStyleInput(BaseModel):
    font_name: str = Field(default="Noto Sans", max_length=128)
    font_size_pct: float = Field(default=4.8, ge=1.5, le=12.0)
    primary_color: str = Field(default="#FFFFFF", max_length=16)
    outline_color: str = Field(default="#000000", max_length=16)
    outline: float = Field(default=2.2, ge=0.0, le=8.0)
    shadow: float = Field(default=1.0, ge=0.0, le=8.0)
    alignment: int = Field(default=2, ge=1, le=9)
    margin_v_pct: float = Field(default=5.5, ge=1.0, le=30.0)


class ExportCreateRequest(BaseModel):
    episode_id: uuid.UUID | None = None
    selected_track_ids: list[uuid.UUID] = Field(min_length=1)
    format: ExportFormat = "mp4"
    container: ExportContainer = "mp4"
    burn_mode: BurnMode = "hard"
    original_subtitle_mode: OriginalSubtitleMode = "keep"
    region_masks: list[RegionMaskInput] = Field(default_factory=list)
    style_settings: SubtitleStyleInput = Field(default_factory=SubtitleStyleInput)
    use_nvenc: bool = True
    crf: int = Field(default=20, ge=12, le=32)
    audio_stream_index: int | None = Field(default=None, ge=0)
    requested_aspect_ratio: str | None = Field(default=None, max_length=32)


class PreviewExportRequest(BaseModel):
    episode_id: uuid.UUID | None = None
    selected_track_ids: list[uuid.UUID] = Field(min_length=1)
    start_ms: int = Field(default=0, ge=0)
    duration_ms: int = Field(default=30_000, ge=1000, le=60_000)
    original_subtitle_mode: OriginalSubtitleMode = "keep"
    region_masks: list[RegionMaskInput] = Field(default_factory=list)
    style_settings: SubtitleStyleInput = Field(default_factory=SubtitleStyleInput)
    use_nvenc: bool = True


class ExportJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    clip_id: uuid.UUID | None = None
    preset_id: uuid.UUID | None = None
    batch_id: uuid.UUID | None = None
    status: str
    selected_track_ids: list[str]
    format: str
    container: str
    video_encoder: str | None
    burn_mode: str
    is_preview: bool
    time_range_ms: dict[str, Any] | None
    original_subtitle_mode: str
    region_masks: list[dict[str, Any]]
    style_settings: dict[str, Any]
    output_media_file_id: uuid.UUID | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None
