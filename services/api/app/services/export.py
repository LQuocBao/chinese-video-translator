from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import (
    Episode,
    ExportJob,
    MediaFile,
    Project,
    SubtitleEntry,
    SubtitleTrack,
)
from app.providers.execution.base import ExecutionBackend
from app.providers.media.ffmpeg import check_disk_preflight
from app.providers.subtitles.exporter import (
    ExportEntry,
    SubtitleStyleConfig,
    render_ass,
    render_srt,
)
from app.schemas.export import ExportCreateRequest, PreviewExportRequest

FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"


class ExportService:
    def __init__(
        self,
        db: Session,
        settings: Settings,
        execution: ExecutionBackend,
    ) -> None:
        self._db = db
        self._settings = settings
        self._execution = execution

    def _get_project(self, project_id: uuid.UUID) -> Project:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError("NOT_FOUND", "Project not found.", status_code=status.HTTP_404_NOT_FOUND)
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
                    "Episode not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            return ep
        return self._db.scalar(
            select(Episode)
            .where(Episode.project_id == project_id)
            .order_by(Episode.episode_index.asc())
        )

    def _collect_export_entries(
        self,
        project_id: uuid.UUID,
        track_ids: list[uuid.UUID],
    ) -> list[ExportEntry]:
        tracks = list(
            self._db.scalars(
                select(SubtitleTrack).where(
                    SubtitleTrack.project_id == project_id,
                    SubtitleTrack.id.in_(track_ids),
                )
            ).all()
        )
        if not tracks:
            raise AppError(
                "VALIDATION_ERROR",
                "No matching subtitle tracks found in project.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        track_type_by_id = {t.id: t.track_type for t in tracks}
        entries = list(
            self._db.scalars(
                select(SubtitleEntry)
                .where(
                    SubtitleEntry.track_id.in_(list(track_type_by_id.keys())),
                    SubtitleEntry.deleted_at.is_(None),
                )
                .order_by(SubtitleEntry.start_ms.asc(), SubtitleEntry.order_index.asc())
            ).all()
        )
        result: list[ExportEntry] = []
        for entry in entries:
            if entry.status == "ignored":
                continue
            text = (entry.translated_text or "").strip() or (entry.source_text or "").strip()
            if not text:
                continue
            result.append(
                ExportEntry(
                    start_ms=entry.start_ms,
                    end_ms=entry.end_ms,
                    text=text,
                    track_type=track_type_by_id.get(entry.track_id, "dialogue"),
                )
            )
        return result

    def build_ass_for_preview(
        self,
        project_id: uuid.UUID,
        *,
        track_ids: list[uuid.UUID],
        display_width: int,
        display_height: int,
        style: SubtitleStyleConfig | None = None,
    ) -> str:
        entries = self._collect_export_entries(project_id, track_ids)
        return render_ass(
            entries,
            display_width=display_width,
            display_height=display_height,
            style=style,
        )

    def create_export(self, project_id: uuid.UUID, req: ExportCreateRequest) -> ExportJob:
        self._get_project(project_id)
        ep = self._resolve_episode(project_id, req.episode_id)
        entries = self._collect_export_entries(project_id, req.selected_track_ids)

        source_media: MediaFile | None = None
        if ep is not None and ep.source_media_id is not None:
            source_media = self._db.get(MediaFile, ep.source_media_id)

        # D-016: Block any explicit conflicting aspect ratio request
        if req.requested_aspect_ratio and source_media is not None:
            meta = source_media.extra_metadata or {}
            dw = int(meta.get("display_width") or source_media.width or 16)
            dh = int(meta.get("display_height") or source_media.height or 9)
            src_ratio = dw / max(1, dh)
            if ":" in req.requested_aspect_ratio:
                p = req.requested_aspect_ratio.split(":", 1)
                try:
                    req_ratio = float(p[0]) / max(0.001, float(p[1]))
                    if abs(src_ratio - req_ratio) > 0.05:
                        raise AppError(
                            "ORIENTATION_MISMATCH",
                            "Output aspect ratio must match source orientation (D-016).",
                            status_code=status.HTTP_409_CONFLICT,
                        )
                except ValueError:
                    pass

        disp_w = 1280
        disp_h = 720
        if source_media is not None:
            meta = source_media.extra_metadata or {}
            disp_w = int(meta.get("display_width") or source_media.width or 1280)
            disp_h = int(meta.get("display_height") or source_media.height or 720)

        style_cfg = SubtitleStyleConfig(
            font_name=req.style_settings.font_name,
            font_size_pct=req.style_settings.font_size_pct,
            primary_color=req.style_settings.primary_color,
            outline_color=req.style_settings.outline_color,
            outline=req.style_settings.outline,
            shadow=req.style_settings.shadow,
            alignment=req.style_settings.alignment,
            margin_v_pct=req.style_settings.margin_v_pct,
        )

        # Subtitle-only export (SRT / ASS) completes immediately and atomically
        if req.format in ("srt", "ass"):
            content = (
                render_srt(entries)
                if req.format == "srt"
                else render_ass(
                    entries,
                    display_width=disp_w,
                    display_height=disp_h,
                    style=style_cfg,
                )
            )
            export_id = uuid.uuid4()
            out_key = f"projects/{project_id}/exports/{export_id}.{req.format}"
            out_path = (self._settings.data_root_dir / out_key).resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(content, encoding="utf-8-sig")

            out_media = MediaFile(
                project_id=project_id,
                episode_id=ep.id if ep else None,
                role="export",
                original_name=f"subtitles_{export_id}.{req.format}",
                storage_key=out_key,
                mime_type="text/plain; charset=utf-8",
                size_bytes=out_path.stat().st_size,
            )
            self._db.add(out_media)
            self._db.flush()

            job = ExportJob(
                id=export_id,
                project_id=project_id,
                status="completed",
                selected_track_ids=[str(tid) for tid in req.selected_track_ids],
                format=req.format,
                container=req.container,
                burn_mode="soft_mux",
                is_preview=False,
                original_subtitle_mode=req.original_subtitle_mode,
                region_masks=[m.model_dump() for m in req.region_masks],
                style_settings=req.style_settings.model_dump(),
                output_media_file_id=out_media.id,
                completed_at=datetime.now(UTC),
            )
            self._db.add(job)
            self._db.commit()
            self._db.refresh(job)
            return job

        # Video export (MP4 / MKV) requires source media & disk preflight, runs in export worker
        if source_media is None:
            raise AppError(
                "VALIDATION_ERROR",
                "Cannot export MP4 without imported source media.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        check_disk_preflight(self._settings.data_root_dir, self._settings.min_free_disk_mb)

        export_id = uuid.uuid4()
        ass_text = render_ass(
            entries,
            display_width=disp_w,
            display_height=disp_h,
            style=style_cfg,
        )
        ass_key = f"projects/{project_id}/exports/{export_id}.ass"
        ass_path = (self._settings.data_root_dir / ass_key).resolve()
        ass_path.parent.mkdir(parents=True, exist_ok=True)
        ass_path.write_text(ass_text, encoding="utf-8-sig")

        job = ExportJob(
            id=export_id,
            project_id=project_id,
            status="queued",
            selected_track_ids=[str(tid) for tid in req.selected_track_ids],
            format="mp4",
            container=req.container,
            burn_mode=req.burn_mode,
            is_preview=False,
            original_subtitle_mode=req.original_subtitle_mode,
            region_masks=[m.model_dump() for m in req.region_masks],
            style_settings={
                **req.style_settings.model_dump(),
                "source_media_id": str(source_media.id),
                "ass_storage_key": ass_key,
                "use_nvenc": req.use_nvenc,
                "crf": req.crf,
                "audio_stream_index": req.audio_stream_index,
            },
        )
        self._db.add(job)
        self._db.commit()
        self._execution.enqueue(
            "worker.export.render", kwargs={"export_id": str(job.id)}, queue="export"
        )
        self._db.refresh(job)
        return job

    def create_preview_export(self, project_id: uuid.UUID, req: PreviewExportRequest) -> ExportJob:
        self._get_project(project_id)
        ep = self._resolve_episode(project_id, req.episode_id)
        if ep is None or ep.source_media_id is None:
            raise AppError(
                "VALIDATION_ERROR",
                "Cannot render preview without imported source media.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        source_media = self._db.get(MediaFile, ep.source_media_id)
        if source_media is None:
            raise AppError(
                "NOT_FOUND", "Source media not found.", status_code=status.HTTP_404_NOT_FOUND
            )

        check_disk_preflight(self._settings.data_root_dir, self._settings.min_free_disk_mb)
        entries = self._collect_export_entries(project_id, req.selected_track_ids)
        meta = source_media.extra_metadata or {}
        disp_w = int(meta.get("display_width") or source_media.width or 1280)
        disp_h = int(meta.get("display_height") or source_media.height or 720)
        style_cfg = SubtitleStyleConfig(
            font_name=req.style_settings.font_name,
            font_size_pct=req.style_settings.font_size_pct,
            primary_color=req.style_settings.primary_color,
            outline_color=req.style_settings.outline_color,
            outline=req.style_settings.outline,
            shadow=req.style_settings.shadow,
            alignment=req.style_settings.alignment,
            margin_v_pct=req.style_settings.margin_v_pct,
        )
        # Re-base subtitle timestamps to preview start_ms
        preview_end = req.start_ms + req.duration_ms
        rebased: list[ExportEntry] = []
        for e in entries:
            if e.end_ms <= req.start_ms or e.start_ms >= preview_end:
                continue
            rebased.append(
                ExportEntry(
                    start_ms=max(0, e.start_ms - req.start_ms),
                    end_ms=min(req.duration_ms, e.end_ms - req.start_ms),
                    text=e.text,
                    track_type=e.track_type,
                )
            )
        export_id = uuid.uuid4()
        ass_key = f"projects/{project_id}/exports/{export_id}_preview.ass"
        ass_path = (self._settings.data_root_dir / ass_key).resolve()
        ass_path.parent.mkdir(parents=True, exist_ok=True)
        ass_path.write_text(
            render_ass(rebased, display_width=disp_w, display_height=disp_h, style=style_cfg),
            encoding="utf-8-sig",
        )

        job = ExportJob(
            id=export_id,
            project_id=project_id,
            status="queued",
            selected_track_ids=[str(tid) for tid in req.selected_track_ids],
            format="mp4",
            container="mp4",
            burn_mode="hard",
            is_preview=True,
            time_range_ms={"start_ms": req.start_ms, "duration_ms": req.duration_ms},
            original_subtitle_mode=req.original_subtitle_mode,
            region_masks=[m.model_dump() for m in req.region_masks],
            style_settings={
                **req.style_settings.model_dump(),
                "source_media_id": str(source_media.id),
                "ass_storage_key": ass_key,
                "use_nvenc": req.use_nvenc,
            },
        )
        self._db.add(job)
        self._db.commit()
        self._execution.enqueue(
            "worker.export.render", kwargs={"export_id": str(job.id)}, queue="export"
        )
        self._db.refresh(job)
        return job

    def get_export(self, export_id: uuid.UUID) -> ExportJob:
        job = self._db.get(ExportJob, export_id)
        if job is None:
            raise AppError(
                "NOT_FOUND",
                "Export job not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return job

    def resolve_download_file(self, export_id: uuid.UUID) -> tuple[Path, str, str]:
        job = self.get_export(export_id)
        if job.output_media_file_id is None:
            raise AppError(
                "VALIDATION_ERROR",
                "Export output is not ready yet.",
                status_code=status.HTTP_409_CONFLICT,
            )
        media = self._db.get(MediaFile, job.output_media_file_id)
        if media is None:
            raise AppError("NOT_FOUND", "Output media record missing.", status_code=404)
        file_path = (self._settings.data_root_dir / media.storage_key).resolve()
        if not file_path.is_file():
            raise AppError("NOT_FOUND", "Output file missing on disk.", status_code=404)
        return file_path, media.original_name, media.mime_type or "application/octet-stream"
