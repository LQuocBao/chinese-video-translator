from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field

EntryStatus = Literal["pending", "translated", "reviewed", "edited", "ignored"]


class TrackUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=255)
    is_visible_default: bool | None = None


class SubtitleEntryCreateRequest(BaseModel):
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    source_text: str | None = Field(default=None, max_length=4000)
    translated_text: str | None = Field(default=None, max_length=4000)
    source_type: Literal["audio", "ocr", "embedded", "manual"] = "manual"
    status: EntryStatus = "edited"


class SubtitleEntryPatchRequest(BaseModel):
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, gt=0)
    source_text: str | None = Field(default=None, max_length=4000)
    translated_text: str | None = Field(default=None, max_length=4000)
    status: EntryStatus | None = None
    restore: bool = False


class SubtitleEntrySplitRequest(BaseModel):
    split_at_ms: int = Field(gt=0)
    first_translated_text: str | None = Field(default=None, max_length=4000)
    second_translated_text: str | None = Field(default=None, max_length=4000)


class SubtitleEntryMergeRequest(BaseModel):
    other_entry_id: uuid.UUID


class SubtitleEntrySplitResponse(BaseModel):
    first: dict[str, object]
    second: dict[str, object]


class BulkEntryActionRequest(BaseModel):
    entry_ids: list[uuid.UUID] | None = None
    shift_ms: int | None = None
    find_text: str | None = None
    replace_text: str | None = None
    set_status: EntryStatus | None = None


class ShiftTrackRequest(BaseModel):
    offset_ms: int
    start_from_ms: int | None = Field(default=None, ge=0)
    end_to_ms: int | None = Field(default=None, ge=0)


class BulkOperationResponse(BaseModel):
    updated_count: int
