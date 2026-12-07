from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.project import EpisodeSummary
from app.schemas.publishing import ClipResponse


class SeriesImportFolderRequest(BaseModel):
    folder_path: str = Field(min_length=1, max_length=2000)
    file_extensions: list[str] = Field(
        default_factory=lambda: [".mp4", ".mkv", ".mov", ".avi", ".webm"]
    )


class SeriesImportFolderResponse(BaseModel):
    episodes: list[EpisodeSummary]
    imported_count: int


class EpisodeReorderRequest(BaseModel):
    episode_ids: list[uuid.UUID] = Field(min_length=1)


class EpisodeUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=255)


class EpisodeStatusSummary(BaseModel):
    id: uuid.UUID
    episode_index: int
    label: str
    duration_ms: int | None
    status: str
    subtitle_entry_count: int
    clip_count: int
    approved_clip_count: int
    exported_clip_count: int
    active_jobs: int


class SeriesStatusResponse(BaseModel):
    project_id: uuid.UUID
    kind: str
    series_title: str | None
    total_episodes: int
    total_clips: int
    approved_clips: int
    exported_clips: int
    episodes: list[EpisodeStatusSummary]


class AutoSplitRequest(BaseModel):
    min_ms: int = Field(default=45_000, ge=3_000, le=600_000)
    target_ms: int = Field(default=75_000, ge=5_000, le=900_000)
    max_ms: int = Field(default=120_000, ge=5_000, le=1_800_000)
    padding_ms: int = Field(default=300, ge=0, le=5_000)
    detect_media_signals: bool = False
    replace_proposed: bool = True


class SplitRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    episode_id: uuid.UUID
    algorithm_version: str
    settings: dict[str, Any]
    summary: dict[str, Any]
    created_at: datetime


class AutoSplitResponse(BaseModel):
    split_runs: list[SplitRunResponse]
    clips: list[ClipResponse]


class BulkClipReviewRequest(BaseModel):
    clip_ids: list[uuid.UUID] = Field(min_length=1)
    review_status: Literal["approved", "rejected", "proposed"]


class BulkClipReviewResponse(BaseModel):
    updated_count: int
    clips: list[ClipResponse]


class ManifestEntry(BaseModel):
    clip_id: uuid.UUID
    episode_index: int
    episode_label: str
    part_index: int
    total_parts: int
    part_label: str
    clip_name: str
    output_filename: str
    storage_key: str
    duration_ms: int | None
    width: int | None
    height: int | None
    preset_name: str | None
    rights_status: str
    post_title: str
    post_description: str
    hashtags: list[str]


class PublishingManifestResponse(BaseModel):
    project_id: uuid.UUID
    project_name: str
    series_title: str | None
    rights_status: str
    total_files: int
    items: list[ManifestEntry]
