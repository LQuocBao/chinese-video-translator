from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.editor import (
    SubtitleEntryMergeRequest,
    SubtitleEntryPatchRequest,
    SubtitleEntrySplitRequest,
    SubtitleEntrySplitResponse,
)
from app.schemas.tracks import SubtitleEntryResponse
from app.services.editor import EditorService, parse_if_match_version

router = APIRouter(prefix="/entries", tags=["editor"])


@router.patch("/{entry_id}", response_model=SubtitleEntryResponse)
def patch_entry(
    entry_id: uuid.UUID,
    payload: SubtitleEntryPatchRequest,
    if_match: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> SubtitleEntryResponse:
    expected_version = parse_if_match_version(if_match)
    entry = EditorService(db).patch_entry(entry_id, payload, expected_version=expected_version)
    return SubtitleEntryResponse.model_validate(entry)


@router.delete("/{entry_id}", response_model=SubtitleEntryResponse)
def delete_entry(
    entry_id: uuid.UUID,
    if_match: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> SubtitleEntryResponse:
    expected_version = parse_if_match_version(if_match)
    entry = EditorService(db).delete_entry(entry_id, expected_version=expected_version)
    return SubtitleEntryResponse.model_validate(entry)


@router.post("/{entry_id}/split", response_model=SubtitleEntrySplitResponse)
def split_entry(
    entry_id: uuid.UUID,
    payload: SubtitleEntrySplitRequest,
    db: Session = Depends(get_db),
) -> SubtitleEntrySplitResponse:
    first, second = EditorService(db).split_entry(entry_id, payload)
    return SubtitleEntrySplitResponse(
        first=SubtitleEntryResponse.model_validate(first).model_dump(mode="json", by_alias=True),
        second=SubtitleEntryResponse.model_validate(second).model_dump(mode="json", by_alias=True),
    )


@router.post("/{entry_id}/merge", response_model=SubtitleEntryResponse)
def merge_entry(
    entry_id: uuid.UUID,
    payload: SubtitleEntryMergeRequest,
    db: Session = Depends(get_db),
) -> SubtitleEntryResponse:
    merged = EditorService(db).merge_entries(entry_id, payload.other_entry_id)
    return SubtitleEntryResponse.model_validate(merged)
