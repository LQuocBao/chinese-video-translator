from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import Episode, MediaFile, Project, SubtitleEntry, SubtitleTrack
from app.providers.subtitles.importer import (
    extract_embedded_subtitle_to_srt,
    parse_subtitle_file,
)


class SubtitleImportService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings

    def _resolve_episode(
        self,
        project_id: uuid.UUID,
        episode_id: uuid.UUID | None,
    ) -> Episode | None:
        if episode_id is not None:
            ep = self._db.scalar(
                select(Episode).where(Episode.id == episode_id, Episode.project_id == project_id)
            )
            if ep is None:
                raise AppError(
                    "NOT_FOUND",
                    "Episode not found in project.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            return ep
        return self._db.scalar(
            select(Episode)
            .where(Episode.project_id == project_id)
            .order_by(Episode.episode_index.asc())
        )

    def import_external_subtitle(
        self,
        project_id: uuid.UUID,
        *,
        filename: str,
        raw_bytes: bytes,
        episode_id: uuid.UUID | None = None,
        language: str = "zh",
        label: str | None = None,
    ) -> tuple[SubtitleTrack, int, str]:
        if self._db.get(Project, project_id) is None:
            raise AppError(
                "NOT_FOUND",
                "Project not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        ep = self._resolve_episode(project_id, episode_id)
        cues, encoding = parse_subtitle_file(filename, raw_bytes)

        track = SubtitleTrack(
            project_id=project_id,
            episode_id=ep.id if ep else None,
            track_type="embedded_source",
            language=language,
            label=label or f"Phụ đề nhập ({Path(filename).name})",
            is_visible_default=False,
            source_kind="imported",
        )
        self._db.add(track)
        self._db.flush()

        for idx, cue in enumerate(cues):
            self._db.add(
                SubtitleEntry(
                    track_id=track.id,
                    start_ms=cue.start_ms,
                    end_ms=cue.end_ms,
                    source_text=cue.text,
                    translated_text=None,
                    source_type="embedded",
                    status="pending",
                    flags=[],
                    extra_metadata={"encoding": encoding, "filename": Path(filename).name},
                    order_index=idx,
                    version=1,
                )
            )

        self._db.commit()
        self._db.refresh(track)
        return track, len(cues), encoding

    def extract_embedded_subtitle(
        self,
        project_id: uuid.UUID,
        *,
        stream_index: int,
        episode_id: uuid.UUID | None = None,
        label: str | None = None,
    ) -> tuple[SubtitleTrack, int]:
        if self._db.get(Project, project_id) is None:
            raise AppError(
                "NOT_FOUND",
                "Project not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        ep = self._resolve_episode(project_id, episode_id)
        if ep is None or ep.source_media_id is None:
            raise AppError(
                "VALIDATION_ERROR",
                "Episode has no source media imported.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        source_media = self._db.get(MediaFile, ep.source_media_id)
        if source_media is None:
            raise AppError(
                "NOT_FOUND",
                "Source media record not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        src_path = (self._settings.data_root_dir / source_media.storage_key).resolve()
        out_key = f"projects/{project_id}/subtitles/embedded_{ep.id}_s{stream_index}.srt"
        out_path = (self._settings.data_root_dir / out_key).resolve()
        extract_embedded_subtitle_to_srt(
            src_path,
            stream_index,
            out_path,
            ffmpeg_bin=self._settings.ffmpeg_bin,
        )
        cues, encoding = parse_subtitle_file(out_path.name, out_path.read_bytes())

        self._db.add(
            MediaFile(
                project_id=project_id,
                episode_id=ep.id,
                role="subtitle_file",
                original_name=out_path.name,
                storage_key=out_key,
                mime_type="application/x-subrip",
                size_bytes=out_path.stat().st_size,
                extra_metadata={"stream_index": stream_index, "encoding": encoding},
            )
        )

        track = SubtitleTrack(
            project_id=project_id,
            episode_id=ep.id,
            track_type="embedded_source",
            language="zh",
            label=label or f"Phụ đề nhúng (stream #{stream_index})",
            is_visible_default=False,
            source_kind="embedded",
        )
        self._db.add(track)
        self._db.flush()

        for idx, cue in enumerate(cues):
            self._db.add(
                SubtitleEntry(
                    track_id=track.id,
                    start_ms=cue.start_ms,
                    end_ms=cue.end_ms,
                    source_text=cue.text,
                    translated_text=None,
                    source_type="embedded",
                    status="pending",
                    flags=[],
                    extra_metadata={"stream_index": stream_index, "encoding": encoding},
                    order_index=idx,
                    version=1,
                )
            )

        self._db.commit()
        self._db.refresh(track)
        return track, len(cues)
