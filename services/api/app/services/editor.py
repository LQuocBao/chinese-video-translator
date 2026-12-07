from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import SubtitleEntry, SubtitleEntryVersion, SubtitleTrack
from app.providers.subtitles.qa_flags import compute_entry_qa_flags
from app.schemas.editor import (
    BulkEntryActionRequest,
    ShiftTrackRequest,
    SubtitleEntryCreateRequest,
    SubtitleEntryPatchRequest,
    SubtitleEntrySplitRequest,
    TrackUpdateRequest,
)


def parse_if_match_version(if_match: str | None) -> int:
    if if_match is None or not if_match.strip():
        raise AppError(
            "VALIDATION_ERROR",
            "Missing required If-Match header.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    raw = if_match.strip().strip('"')
    if raw.startswith("W/"):
        raw = raw[2:].strip('"')
    try:
        ver = int(raw)
        if ver < 1:
            raise ValueError
        return ver
    except ValueError as exc:
        raise AppError(
            "VALIDATION_ERROR",
            "Invalid If-Match version header.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        ) from exc


class EditorService:
    def __init__(self, db: Session) -> None:
        self._db = db

    def _get_track(self, track_id: uuid.UUID) -> SubtitleTrack:
        track = self._db.get(SubtitleTrack, track_id)
        if track is None:
            raise AppError(
                "NOT_FOUND",
                "Subtitle track not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return track

    def _get_entry(self, entry_id: uuid.UUID, *, include_deleted: bool = False) -> SubtitleEntry:
        entry = self._db.get(SubtitleEntry, entry_id)
        if entry is None or (entry.deleted_at is not None and not include_deleted):
            raise AppError(
                "NOT_FOUND",
                "Subtitle entry not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return entry

    def _check_version(self, entry: SubtitleEntry, expected_version: int) -> None:
        if entry.version != expected_version:
            raise AppError(
                "VERSION_CONFLICT",
                f"Entry version mismatch: expected {expected_version}, current is {entry.version}.",
                status_code=status.HTTP_409_CONFLICT,
                details={
                    "current_version": entry.version,
                    "entry": {
                        "id": str(entry.id),
                        "start_ms": entry.start_ms,
                        "end_ms": entry.end_ms,
                        "source_text": entry.source_text,
                        "translated_text": entry.translated_text,
                        "status": entry.status,
                        "version": entry.version,
                    },
                },
            )

    def _record_version(self, entry: SubtitleEntry, change_source: str = "user") -> None:
        max_ver = self._db.scalar(
            select(func.coalesce(func.max(SubtitleEntryVersion.version_number), 0)).where(
                SubtitleEntryVersion.subtitle_entry_id == entry.id
            )
        )
        self._db.add(
            SubtitleEntryVersion(
                subtitle_entry_id=entry.id,
                version_number=int(max_ver or 0) + 1,
                source_text_snapshot=entry.source_text,
                translated_text_snapshot=entry.translated_text,
                change_source=change_source,
            )
        )

    def _recompute_track(self, track_id: uuid.UUID) -> None:
        entries = list(
            self._db.scalars(
                select(SubtitleEntry)
                .where(SubtitleEntry.track_id == track_id, SubtitleEntry.deleted_at.is_(None))
                .order_by(SubtitleEntry.start_ms.asc(), SubtitleEntry.order_index.asc())
            ).all()
        )
        for idx, entry in enumerate(entries):
            entry.order_index = idx
            prev_end = entries[idx - 1].end_ms if idx > 0 else None
            next_start = entries[idx + 1].start_ms if idx + 1 < len(entries) else None
            entry.flags = compute_entry_qa_flags(
                source_text=entry.source_text,
                translated_text=entry.translated_text,
                start_ms=entry.start_ms,
                end_ms=entry.end_ms,
                prev_end_ms=prev_end,
                next_start_ms=next_start,
            )

    def update_track(self, track_id: uuid.UUID, payload: TrackUpdateRequest) -> SubtitleTrack:
        track = self._get_track(track_id)
        for field, val in payload.model_dump(exclude_unset=True).items():
            setattr(track, field, val)
        self._db.commit()
        self._db.refresh(track)
        return track

    def create_entry(
        self,
        track_id: uuid.UUID,
        payload: SubtitleEntryCreateRequest,
    ) -> SubtitleEntry:
        self._get_track(track_id)
        if payload.end_ms <= payload.start_ms:
            raise AppError(
                "VALIDATION_ERROR",
                "end_ms must be greater than start_ms.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        entry = SubtitleEntry(
            track_id=track_id,
            start_ms=payload.start_ms,
            end_ms=payload.end_ms,
            source_text=payload.source_text,
            translated_text=payload.translated_text,
            source_type=payload.source_type,
            status=payload.status,
            flags=[],
            extra_metadata={},
            order_index=0,
            version=1,
        )
        self._db.add(entry)
        self._db.flush()
        self._record_version(entry, "user")
        self._recompute_track(track_id)
        self._db.commit()
        self._db.refresh(entry)
        return entry

    def patch_entry(
        self,
        entry_id: uuid.UUID,
        payload: SubtitleEntryPatchRequest,
        *,
        expected_version: int,
    ) -> SubtitleEntry:
        entry = self._get_entry(entry_id, include_deleted=payload.restore)
        self._check_version(entry, expected_version)

        updates = payload.model_dump(exclude_unset=True, exclude={"restore"})
        new_start = int(updates.get("start_ms", entry.start_ms))
        new_end = int(updates.get("end_ms", entry.end_ms))
        if new_end <= new_start or new_start < 0:
            raise AppError(
                "VALIDATION_ERROR",
                "Subtitle timing must satisfy 0 <= start_ms < end_ms.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        if payload.restore:
            entry.deleted_at = None
        for field, val in updates.items():
            setattr(entry, field, val)

        if "translated_text" in updates and "status" not in updates:
            entry.status = "edited"
        entry.version += 1
        entry.updated_at = datetime.now(UTC)
        self._record_version(entry, "user")
        self._recompute_track(entry.track_id)
        self._db.commit()
        self._db.refresh(entry)
        return entry

    def delete_entry(self, entry_id: uuid.UUID, *, expected_version: int) -> SubtitleEntry:
        entry = self._get_entry(entry_id)
        self._check_version(entry, expected_version)
        entry.deleted_at = datetime.now(UTC)
        entry.version += 1
        self._recompute_track(entry.track_id)
        self._db.commit()
        self._db.refresh(entry)
        return entry

    def split_entry(
        self,
        entry_id: uuid.UUID,
        payload: SubtitleEntrySplitRequest,
    ) -> tuple[SubtitleEntry, SubtitleEntry]:
        entry = self._get_entry(entry_id)
        if payload.split_at_ms <= entry.start_ms or payload.split_at_ms >= entry.end_ms:
            raise AppError(
                "VALIDATION_ERROR",
                "split_at_ms must fall strictly inside (start_ms, end_ms).",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        orig_end = entry.end_ms
        entry.end_ms = payload.split_at_ms
        if payload.first_translated_text is not None:
            entry.translated_text = payload.first_translated_text
        entry.status = "edited"
        entry.version += 1
        self._record_version(entry, "user")

        second = SubtitleEntry(
            track_id=entry.track_id,
            segment_id=entry.segment_id,
            start_ms=payload.split_at_ms,
            end_ms=orig_end,
            source_text=entry.source_text,
            translated_text=payload.second_translated_text
            if payload.second_translated_text is not None
            else entry.translated_text,
            source_type=entry.source_type,
            confidence=entry.confidence,
            status="edited",
            flags=[],
            extra_metadata={**entry.extra_metadata, "split_from": str(entry.id)},
            order_index=entry.order_index + 1,
            version=1,
        )
        self._db.add(second)
        self._db.flush()
        self._record_version(second, "user")
        self._recompute_track(entry.track_id)
        self._db.commit()
        self._db.refresh(entry)
        self._db.refresh(second)
        return entry, second

    def merge_entries(self, entry_id: uuid.UUID, other_entry_id: uuid.UUID) -> SubtitleEntry:
        first = self._get_entry(entry_id)
        second = self._get_entry(other_entry_id)
        if first.id == second.id or first.track_id != second.track_id:
            raise AppError(
                "VALIDATION_ERROR",
                "Can only merge two distinct entries in the same track.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        ordered = sorted([first, second], key=lambda e: (e.start_ms, e.order_index))
        keep, drop = ordered[0], ordered[1]

        keep.end_ms = max(keep.end_ms, drop.end_ms)
        src_parts = [p for p in (keep.source_text, drop.source_text) if p and p.strip()]
        vi_parts = [p for p in (keep.translated_text, drop.translated_text) if p and p.strip()]
        keep.source_text = " ".join(src_parts) if src_parts else None
        keep.translated_text = " ".join(vi_parts) if vi_parts else None
        keep.status = "edited"
        keep.version += 1
        drop.deleted_at = datetime.now(UTC)
        drop.version += 1

        self._record_version(keep, "user")
        self._recompute_track(keep.track_id)
        self._db.commit()
        self._db.refresh(keep)
        return keep

    def bulk_update(self, track_id: uuid.UUID, payload: BulkEntryActionRequest) -> int:
        self._get_track(track_id)
        stmt = select(SubtitleEntry).where(
            SubtitleEntry.track_id == track_id,
            SubtitleEntry.deleted_at.is_(None),
        )
        if payload.entry_ids:
            stmt = stmt.where(SubtitleEntry.id.in_(payload.entry_ids))
        entries = list(self._db.scalars(stmt).all())
        updated = 0
        for entry in entries:
            changed = False
            if payload.shift_ms:
                new_start = max(0, entry.start_ms + payload.shift_ms)
                dur = entry.end_ms - entry.start_ms
                entry.start_ms = new_start
                entry.end_ms = new_start + dur
                changed = True
            if (
                payload.find_text
                and payload.replace_text is not None
                and entry.translated_text
                and payload.find_text in entry.translated_text
            ):
                entry.translated_text = entry.translated_text.replace(
                    payload.find_text,
                    payload.replace_text,
                )
                changed = True
            if payload.set_status is not None and entry.status != payload.set_status:
                entry.status = payload.set_status
                changed = True
            if changed:
                entry.version += 1
                self._record_version(entry, "user")
                updated += 1

        if updated:
            self._recompute_track(track_id)
            self._db.commit()
        return updated

    def shift_range(self, track_id: uuid.UUID, payload: ShiftTrackRequest) -> int:
        self._get_track(track_id)
        stmt = select(SubtitleEntry).where(
            SubtitleEntry.track_id == track_id,
            SubtitleEntry.deleted_at.is_(None),
        )
        if payload.start_from_ms is not None:
            stmt = stmt.where(SubtitleEntry.start_ms >= payload.start_from_ms)
        if payload.end_to_ms is not None:
            stmt = stmt.where(SubtitleEntry.end_ms <= payload.end_to_ms)

        entries = list(self._db.scalars(stmt).all())
        for entry in entries:
            dur = entry.end_ms - entry.start_ms
            new_start = max(0, entry.start_ms + payload.offset_ms)
            entry.start_ms = new_start
            entry.end_ms = new_start + dur
            entry.version += 1
            self._record_version(entry, "user")
        if entries:
            self._recompute_track(track_id)
            self._db.commit()
        return len(entries)
