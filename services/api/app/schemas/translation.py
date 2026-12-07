from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

NameConvention = Literal["han_viet", "pinyin", "keep_original", "custom"]
TrackScope = Literal["dialogue", "on_screen_text"]
TranslationStyle = Literal["natural", "literal", "concise", "title_card"]


class GlossaryTermCreate(BaseModel):
    source_term: str = Field(min_length=1, max_length=255)
    target_term: str = Field(min_length=1, max_length=255)
    track_scope: TrackScope | None = None
    notes: str | None = Field(default=None, max_length=2000)
    case_sensitive: bool = False


class GlossaryTermUpdate(BaseModel):
    source_term: str | None = Field(default=None, min_length=1, max_length=255)
    target_term: str | None = Field(default=None, min_length=1, max_length=255)
    track_scope: TrackScope | None = None
    notes: str | None = Field(default=None, max_length=2000)
    case_sensitive: bool | None = None


class GlossaryTermResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None
    source_term: str
    target_term: str
    track_scope: str | None
    notes: str | None
    case_sensitive: bool
    created_at: datetime
    updated_at: datetime


class GlossaryTermListResponse(BaseModel):
    items: list[GlossaryTermResponse]
    total: int


class CharacterCreate(BaseModel):
    name_source: str = Field(min_length=1, max_length=255)
    name_translated: str = Field(min_length=1, max_length=255)
    name_convention: NameConvention = "han_viet"
    description: str | None = Field(default=None, max_length=2000)
    preferred_pronouns: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=2000)


class CharacterUpdate(BaseModel):
    name_source: str | None = Field(default=None, min_length=1, max_length=255)
    name_translated: str | None = Field(default=None, min_length=1, max_length=255)
    name_convention: NameConvention | None = None
    description: str | None = Field(default=None, max_length=2000)
    preferred_pronouns: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=2000)


class CharacterResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    name_source: str
    name_translated: str
    name_convention: str
    description: str | None
    preferred_pronouns: str | None
    notes: str | None


class CharacterListResponse(BaseModel):
    items: list[CharacterResponse]
    total: int


class AffectedEntryItem(BaseModel):
    entry_id: uuid.UUID
    track_id: uuid.UUID
    episode_id: uuid.UUID | None
    start_ms: int
    end_ms: int
    source_text: str | None
    translated_text: str | None
    status: str


class TermAffectedEntriesResponse(BaseModel):
    term_id: uuid.UUID
    source_term: str
    target_term: str
    items: list[AffectedEntryItem]
    total: int


class TranslationEstimateRequest(BaseModel):
    episode_ids: list[uuid.UUID] | None = None
    track_types: list[str] = Field(default_factory=lambda: ["dialogue", "on_screen_text"])
    provider_name: str | None = None
    include_already_translated: bool = False


class TranslationEstimateResponse(BaseModel):
    provider_name: str
    model_name: str
    is_cloud: bool
    entry_count: int
    source_char_count: int
    estimated_input_tokens: int
    estimated_output_tokens: int
    estimated_cost_usd: float


class TranslateTrackRequest(BaseModel):
    entry_ids: list[uuid.UUID] | None = None
    provider_name: str | None = None
    style: TranslationStyle = "natural"
    batch_size: int = Field(default=20, ge=1, le=50)
    context_window: int = Field(default=3, ge=0, le=10)
    overwrite_manual: bool = False
    use_translation_memory: bool = True
    cloud_privacy_confirmed: bool = False


class RetranslateEntryRequest(BaseModel):
    provider_name: str | None = None
    style: TranslationStyle = "natural"
    overwrite_manual: bool = False
    cloud_privacy_confirmed: bool = False


class TranslationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    track_id: uuid.UUID | None
    provider_name: str
    model_name: str
    prompt_version: str
    style: str
    status: str
    settings: dict[str, Any]
    created_at: datetime
    completed_at: datetime | None


class TranslationRunListResponse(BaseModel):
    items: list[TranslationRunResponse]
    total: int


class SubtitleEntryVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subtitle_entry_id: uuid.UUID
    translation_run_id: uuid.UUID | None
    version_number: int
    source_text_snapshot: str | None
    translated_text_snapshot: str | None
    change_source: str
    provider_name: str | None
    model_name: str | None
    prompt_version: str | None
    created_at: datetime


class SubtitleEntryVersionListResponse(BaseModel):
    items: list[SubtitleEntryVersionResponse]
    total: int


class QAFlagSummaryResponse(BaseModel):
    project_id: uuid.UUID
    total_flagged_entries: int
    counts_by_flag: dict[str, int]
    flagged_entry_ids: list[uuid.UUID]


class ProviderHealthItem(BaseModel):
    provider_name: str
    is_cloud: bool
    configured: bool
    available: bool
    status: str
    model_name: str | None
    detail: str | None


class TranslationSettingsResponse(BaseModel):
    default_provider: str
    providers: list[ProviderHealthItem]
