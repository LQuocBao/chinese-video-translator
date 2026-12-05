from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ProjectKind = Literal["single", "series"]
RightsStatus = Literal["own", "licensed", "other", "unspecified"]


class EpisodeSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    episode_index: int
    label: str
    duration_ms: int | None
    status: str
    created_at: datetime
    updated_at: datetime


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    kind: ProjectKind = "single"
    series_title: str | None = Field(default=None, max_length=255)
    naming_template: str | None = Field(default=None, max_length=500)
    part_label_template: str | None = Field(default="Phần {part}/{total}", max_length=255)
    source_language: str = Field(default="zh", min_length=2, max_length=16)
    target_language: str = Field(default="vi", min_length=2, max_length=16)
    rights_status: RightsStatus = "unspecified"
    rights_note: str | None = Field(default=None, max_length=4000)
    settings: dict[str, Any] = Field(default_factory=dict)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    series_title: str | None = Field(default=None, max_length=255)
    naming_template: str | None = Field(default=None, max_length=500)
    part_label_template: str | None = Field(default=None, max_length=255)
    rights_status: RightsStatus | None = None
    rights_note: str | None = Field(default=None, max_length=4000)
    settings: dict[str, Any] | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    status: str
    kind: str
    series_title: str | None
    naming_template: str | None
    part_label_template: str | None
    source_language: str
    target_language: str
    rights_status: str
    rights_note: str | None
    settings: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    episodes: list[EpisodeSummary] = Field(default_factory=list)


class ProjectListResponse(BaseModel):
    items: list[ProjectResponse]
    next_cursor: str | None = None
    total: int


class ProjectDeleteResponse(BaseModel):
    id: uuid.UUID
    action: Literal["archived", "deleted"]
    archived_at: datetime | None = None
