from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MediaImportRequest(BaseModel):
    local_path: str = Field(min_length=1, max_length=2048)
    episode_id: uuid.UUID | None = None
    audio_stream_index: int | None = Field(default=None, ge=0)


class MediaFileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    episode_id: uuid.UUID | None
    role: str
    original_name: str
    storage_key: str
    mime_type: str | None
    size_bytes: int
    sha256: str | None
    duration_ms: int | None
    width: int | None
    height: int | None
    frame_rate: str | None
    video_codec: str | None
    audio_codec: str | None
    extra_metadata: dict[str, Any] = Field(serialization_alias="metadata")
    created_at: datetime


class MediaListResponse(BaseModel):
    items: list[MediaFileResponse]
    total: int


class ProxyJobRequest(BaseModel):
    audio_stream_index: int | None = Field(default=None, ge=0)
    max_height: int = Field(default=720, ge=240, le=2160)
