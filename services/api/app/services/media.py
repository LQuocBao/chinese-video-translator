from __future__ import annotations

import hashlib
import mimetypes
import os
import re
import uuid
from collections.abc import Iterator
from pathlib import Path

from fastapi import UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import Episode, MediaFile, Project
from app.providers.media.ffmpeg import check_disk_preflight
from app.providers.media.ffprobe import probe_media
from app.providers.storage.local import LocalFilesystemStorage

_UNSAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_STREAM_CHUNK_BYTES = 1024 * 1024  # 1 MiB


def sanitize_filename(name: str) -> str:
    base = Path(name).name.strip()
    cleaned = _UNSAFE_FILENAME_RE.sub("_", base).strip(". ")
    return cleaned or "media.bin"


def _stream_copy_and_hash(src: Path, dst: Path) -> tuple[int, str]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.{uuid.uuid4().hex}.tmp")
    hasher = hashlib.sha256()
    total = 0
    try:
        with src.open("rb") as fin, tmp.open("wb") as fout:
            while True:
                chunk = fin.read(_STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                fout.write(chunk)
                hasher.update(chunk)
                total += len(chunk)
        os.replace(tmp, dst)
        return total, hasher.hexdigest()
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


async def _stream_upload_and_hash(upload: UploadFile, dst: Path) -> tuple[int, str]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.{uuid.uuid4().hex}.tmp")
    hasher = hashlib.sha256()
    total = 0
    try:
        with tmp.open("wb") as fout:
            while True:
                chunk = await upload.read(_STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                fout.write(chunk)
                hasher.update(chunk)
                total += len(chunk)
        os.replace(tmp, dst)
        return total, hasher.hexdigest()
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


class MediaService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings
        self._storage = LocalFilesystemStorage(settings.data_root_dir)

    def _get_project(self, project_id: uuid.UUID) -> Project:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError(
                "NOT_FOUND",
                "Project not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return project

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

    def _validate_local_import_path(self, raw_path: str) -> Path:
        allowed_roots = self._settings.allowed_import_roots_list
        if not allowed_roots:
            raise AppError(
                "PATH_NOT_ALLOWED",
                "Local import roots are not configured (ALLOWED_IMPORT_ROOTS is empty).",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        candidate = Path(raw_path).resolve()
        if not candidate.is_file():
            raise AppError(
                "NOT_FOUND",
                "Source file not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        for root in allowed_roots:
            try:
                candidate.relative_to(root)
                return candidate
            except ValueError:
                continue
        raise AppError(
            "PATH_NOT_ALLOWED",
            "Path is outside configured ALLOWED_IMPORT_ROOTS.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    def _persist_source_media(
        self,
        *,
        project: Project,
        episode: Episode | None,
        original_name: str,
        storage_key: str,
        target_path: Path,
        size_bytes: int,
        sha256: str,
        audio_stream_index: int | None,
    ) -> MediaFile:
        probe = probe_media(target_path, ffprobe_bin=self._settings.ffprobe_bin)
        meta = probe.to_metadata_dict()
        if audio_stream_index is not None:
            valid_indices = {s.index for s in probe.audio_streams}
            if audio_stream_index not in valid_indices:
                raise AppError(
                    "VALIDATION_ERROR",
                    f"Audio stream index {audio_stream_index} not found in source media.",
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
            meta["selected_audio_stream_index"] = audio_stream_index
        elif probe.audio_streams:
            meta["selected_audio_stream_index"] = probe.audio_streams[0].index

        mime_type, _ = mimetypes.guess_type(original_name)
        media = MediaFile(
            project_id=project.id,
            episode_id=episode.id if episode else None,
            role="source_video",
            original_name=original_name,
            storage_key=storage_key,
            mime_type=mime_type,
            size_bytes=size_bytes,
            sha256=sha256,
            duration_ms=probe.duration_ms,
            width=probe.width,
            height=probe.height,
            frame_rate=probe.frame_rate,
            video_codec=probe.video_codec,
            audio_codec=probe.audio_codec,
            extra_metadata=meta,
        )
        self._db.add(media)
        self._db.flush()

        if episode is not None:
            episode.source_media_id = media.id
            episode.duration_ms = probe.duration_ms
            episode.status = "ready_for_recognition"
        project.status = "ready_for_recognition"
        self._db.commit()
        self._db.refresh(media)
        return media

    def import_local_media(
        self,
        project_id: uuid.UUID,
        *,
        local_path: str,
        episode_id: uuid.UUID | None = None,
        audio_stream_index: int | None = None,
    ) -> MediaFile:
        project = self._get_project(project_id)
        episode = self._resolve_episode(project_id, episode_id)
        src_path = self._validate_local_import_path(local_path)
        check_disk_preflight(self._settings.data_root_dir, self._settings.min_free_disk_mb)

        safe_name = sanitize_filename(src_path.name)
        storage_key = f"projects/{project.id}/source/{uuid.uuid4().hex}_{safe_name}"
        dst_path = self._storage.root_dir / storage_key
        size_bytes, sha256 = _stream_copy_and_hash(src_path, dst_path)

        try:
            return self._persist_source_media(
                project=project,
                episode=episode,
                original_name=src_path.name,
                storage_key=storage_key,
                target_path=dst_path,
                size_bytes=size_bytes,
                sha256=sha256,
                audio_stream_index=audio_stream_index,
            )
        except Exception:
            dst_path.unlink(missing_ok=True)
            raise

    async def upload_media(
        self,
        project_id: uuid.UUID,
        upload: UploadFile,
        *,
        episode_id: uuid.UUID | None = None,
        audio_stream_index: int | None = None,
    ) -> MediaFile:
        project = self._get_project(project_id)
        episode = self._resolve_episode(project_id, episode_id)
        check_disk_preflight(self._settings.data_root_dir, self._settings.min_free_disk_mb)

        orig_name = upload.filename or "upload.mp4"
        safe_name = sanitize_filename(orig_name)
        storage_key = f"projects/{project.id}/source/{uuid.uuid4().hex}_{safe_name}"
        dst_path = self._storage.root_dir / storage_key
        size_bytes, sha256 = await _stream_upload_and_hash(upload, dst_path)

        try:
            return self._persist_source_media(
                project=project,
                episode=episode,
                original_name=orig_name,
                storage_key=storage_key,
                target_path=dst_path,
                size_bytes=size_bytes,
                sha256=sha256,
                audio_stream_index=audio_stream_index,
            )
        except Exception:
            dst_path.unlink(missing_ok=True)
            raise

    def list_project_media(self, project_id: uuid.UUID) -> list[MediaFile]:
        self._get_project(project_id)
        stmt = (
            select(MediaFile)
            .where(MediaFile.project_id == project_id)
            .order_by(MediaFile.created_at.desc())
        )
        return list(self._db.scalars(stmt).all())

    def get_media(self, media_id: uuid.UUID) -> MediaFile:
        media = self._db.get(MediaFile, media_id)
        if media is None:
            raise AppError(
                "NOT_FOUND",
                "Media file not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return media

    def resolve_media_path(self, media: MediaFile) -> Path:
        path = (self._storage.root_dir / media.storage_key).resolve()
        try:
            path.relative_to(self._storage.root_dir)
        except ValueError as exc:
            raise AppError(
                "PATH_NOT_ALLOWED",
                "Media path escapes storage root.",
                status_code=status.HTTP_403_FORBIDDEN,
            ) from exc
        if not path.is_file():
            raise AppError(
                "NOT_FOUND",
                "Media file missing on disk.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return path


def iter_file_range(
    path: Path, start: int, length: int, chunk_size: int = 65536
) -> Iterator[bytes]:
    with path.open("rb") as fh:
        fh.seek(start)
        remaining = length
        while remaining > 0:
            data = fh.read(min(chunk_size, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data
