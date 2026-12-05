from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class JobSegmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    segment_index: int
    start_ms: int
    end_ms: int
    status: str
    completed_stage: str | None
    retry_count: int
    error_message: str | None


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    episode_id: uuid.UUID | None
    job_type: str
    status: str
    progress_percent: float | None
    current_stage: str | None
    settings: dict[str, Any]
    error_code: str | None
    error_message: str | None
    retry_count: int
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class JobEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    seq: int
    event_type: str
    stage: str | None
    progress_percent: float | None
    message: str
    payload: dict[str, Any]
    created_at: datetime


class JobEventListResponse(BaseModel):
    items: list[JobEventResponse]
    total: int


class ASRJobRequest(BaseModel):
    episode_ids: list[uuid.UUID] | None = None
    scope: Literal["all", "selected"] = "all"
    audio_stream_index: int | None = Field(default=None, ge=0)
    language: str | None = Field(default="zh", max_length=16)
    model_name: str | None = Field(default=None, max_length=64)
    compute_type: str | None = Field(default=None, max_length=32)
    vad_filter: bool = True
    condition_on_previous_text: bool = False
    initial_prompt: str | None = Field(default=None, max_length=1000)
    opencc_mode: Literal["t2s", "s2t"] | None = None
    chunk_ms: int = Field(default=45_000, ge=5_000, le=600_000)
    overlap_ms: int = Field(default=3_000, ge=0, le=30_000)


class JobFanoutResponse(BaseModel):
    jobs: list[JobResponse]
    total: int
