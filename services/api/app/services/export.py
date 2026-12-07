from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import (
    Clip,
    Episode,
    ExportJob,
    ExportPreset,
    MediaFile,
    PostMetadata,
    Project,
    SubtitleEntry,
    SubtitleTrack,
)
from app.providers.execution.base import ExecutionBackend
from app.providers.media.export_renderer import compute_target_display_dimensions
from app.providers.media.ffmpeg import check_disk_preflight
from app.providers.subtitles.exporter import (
    ExportEntry,
    SubtitleStyleConfig,
    rebase_entries_for_clip,
    render_ass,
    render_srt,
)
from app.schemas.export import ExportCreateRequest, PreviewExportRequest
from app.schemas.publishing import (
    BatchExportRequest,
    BatchExportResponse,
    BatchExportStatusResponse,
    ExportValidationItem,
    ExportValidationRequest,
    ExportValidationResponse,
)
from app.schemas.series import ManifestEntry, PublishingManifestResponse
from app.services.media import sanitize_filename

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

    @staticmethod
    def _orientation_label(disp_w: int, disp_h: int) -> str:
        if disp_w > disp_h:
            return "landscape"
        if disp_h > disp_w:
            return "portrait"
        return "square"

    def validate_export(
        self, project_id: uuid.UUID, req: ExportValidationRequest
    ) -> ExportValidationResponse:
        self._get_project(project_id)
        blockers: list[ExportValidationItem] = []
        warnings: list[ExportValidationItem] = []

        preset: ExportPreset | None = None
        if req.preset_id is not None:
            preset = self._db.get(ExportPreset, req.preset_id)
            if preset is None:
                blockers.append(
                    ExportValidationItem(
                        code="PRESET_NOT_FOUND",
                        severity="blocker",
                        message="Selected export preset was not found.",
                        acknowledgable=False,
                    )
                )

        clips: list[Clip] = []
        if req.clip_ids:
            clips = list(
                self._db.scalars(
                    select(Clip)
                    .where(Clip.project_id == project_id, Clip.id.in_(req.clip_ids))
                    .order_by(Clip.order_index.asc())
                ).all()
            )
            found_ids = {c.id for c in clips}
            for cid in req.clip_ids:
                if cid not in found_ids:
                    blockers.append(
                        ExportValidationItem(
                            code="CLIP_NOT_FOUND",
                            severity="blocker",
                            message=f"Clip {cid} not found in project.",
                            clip_id=cid,
                            acknowledgable=False,
                        )
                    )

        preset_settings = preset.settings if preset else {}
        max_duration_s = preset_settings.get("max_duration_s")
        expected_orientations = preset_settings.get("expected_orientations") or []

        for clip in clips:
            if clip.review_status != "approved":
                blockers.append(
                    ExportValidationItem(
                        code="CLIP_NOT_APPROVED",
                        severity="blocker",
                        message=(
                            f"Clip '{clip.name}' is '{clip.review_status}'; approve before export."
                        ),
                        clip_id=clip.id,
                        acknowledgable=False,
                    )
                )
            clip_dur_s = (clip.end_ms - clip.start_ms) / 1000.0
            if max_duration_s and clip_dur_s > float(max_duration_s):
                warnings.append(
                    ExportValidationItem(
                        code="PRESET_DURATION_EXCEEDED",
                        severity="warning",
                        message=(
                            f"Clip '{clip.name}' ({clip_dur_s:.1f}s) exceeds preset limit "
                            f"({max_duration_s}s)."
                        ),
                        clip_id=clip.id,
                        acknowledgable=True,
                    )
                )

            ep = self._db.get(Episode, clip.episode_id)
            if ep and ep.source_media_id:
                src = self._db.get(MediaFile, ep.source_media_id)
                if src:
                    meta = src.extra_metadata or {}
                    dw = int(meta.get("display_width") or src.width or 1280)
                    dh = int(meta.get("display_height") or src.height or 720)
                    orient = self._orientation_label(dw, dh)
                    if expected_orientations and orient not in expected_orientations:
                        warnings.append(
                            ExportValidationItem(
                                code="ORIENTATION_MISMATCH",
                                severity="warning",
                                message=(
                                    f"Clip '{clip.name}' is {orient} ({dw}x{dh}), whereas preset "
                                    f"'{preset.name if preset else ''}' targets "
                                    f"{expected_orientations}. "
                                    "Output will keep source orientation (D-016)."
                                ),
                                clip_id=clip.id,
                                acknowledgable=True,
                            )
                        )

        # Check subtitle entries in selected tracks
        entries = list(
            self._db.scalars(
                select(SubtitleEntry).where(
                    SubtitleEntry.track_id.in_(req.selected_track_ids),
                    SubtitleEntry.deleted_at.is_(None),
                    SubtitleEntry.status != "ignored",
                )
            ).all()
        )
        missing_trans = 0
        qa_warns = 0
        for e in entries:
            if (e.source_text or "").strip() and not (e.translated_text or "").strip():
                missing_trans += 1
            if any(
                f in (e.flags or [])
                for f in ("TEXT_OVERFLOW", "BAD_TIME_RANGE", "TOO_MANY_LINES")
            ):
                qa_warns += 1

        if missing_trans > 0:
            warnings.append(
                ExportValidationItem(
                    code="MISSING_TRANSLATION",
                    severity="warning",
                    message=f"{missing_trans} subtitle entries have no Vietnamese translation yet.",
                    acknowledgable=True,
                )
            )
        if qa_warns > 0:
            warnings.append(
                ExportValidationItem(
                    code="QA_FLAG_WARNING",
                    severity="warning",
                    message=f"{qa_warns} subtitle entries have QA warnings (overflow/timing).",
                    acknowledgable=True,
                )
            )

        if req.original_subtitle_mode == "cover_region" and not req.region_masks:
            has_clip_masks = any(
                bool((c.extra_metadata or {}).get("cover_regions")) for c in clips
            )
            if not has_clip_masks:
                warnings.append(
                    ExportValidationItem(
                        code="NO_COVER_REGION",
                        severity="warning",
                        message=(
                            "Original subtitle mode is cover_region but no region masks are set."
                        ),
                        acknowledgable=True,
                    )
                )

        return ExportValidationResponse(
            valid=len(blockers) == 0,
            blockers=blockers,
            warnings=warnings,
        )

    def create_batch_export(
        self, project_id: uuid.UUID, req: BatchExportRequest
    ) -> BatchExportResponse:
        validation = self.validate_export(
            project_id,
            ExportValidationRequest(
                clip_ids=req.clip_ids,
                selected_track_ids=req.selected_track_ids,
                preset_id=req.preset_id,
                burn_mode=req.burn_mode,
                original_subtitle_mode=req.original_subtitle_mode,
                region_masks=req.region_masks,
                style_settings=req.style_settings,
            ),
        )
        if validation.blockers:
            raise AppError(
                "VALIDATION_ERROR",
                validation.blockers[0].message,
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                details={"blockers": [b.model_dump(mode="json") for b in validation.blockers]},
            )
        if validation.warnings and not req.validation_ack.get("acknowledged"):
            raise AppError(
                "VALIDATION_ACK_REQUIRED",
                "Export has warnings that require acknowledgement before starting batch.",
                status_code=status.HTTP_409_CONFLICT,
                details={"warnings": [w.model_dump(mode="json") for w in validation.warnings]},
            )

        check_disk_preflight(self._settings.data_root_dir, self._settings.min_free_disk_mb)
        entries = self._collect_export_entries(project_id, req.selected_track_ids)
        project = self._get_project(project_id)
        preset = self._db.get(ExportPreset, req.preset_id) if req.preset_id else None
        preset_settings = preset.settings if preset else {}

        batch_id = uuid.uuid4()
        clips = list(
            self._db.scalars(
                select(Clip)
                .where(Clip.project_id == project_id, Clip.id.in_(req.clip_ids))
                .order_by(Clip.order_index.asc())
            ).all()
        )
        # Count total parts per episode for {total} formatting
        all_ep_clips = list(
            self._db.scalars(select(Clip).where(Clip.project_id == project_id)).all()
        )
        total_by_ep: dict[uuid.UUID, int] = {}
        for c in all_ep_clips:
            total_by_ep[c.episode_id] = total_by_ep.get(c.episode_id, 0) + 1

        jobs: list[ExportJob] = []
        jobs_to_enqueue: list[ExportJob] = []

        for clip in clips:
            if req.skip_completed:
                existing_done = self._db.scalar(
                    select(ExportJob)
                    .where(
                        ExportJob.project_id == project_id,
                        ExportJob.clip_id == clip.id,
                        ExportJob.preset_id == req.preset_id,
                        ExportJob.status == "completed",
                        ExportJob.output_media_file_id.is_not(None),
                    )
                    .order_by(ExportJob.completed_at.desc())
                )
                if existing_done and existing_done.output_media_file_id:
                    done_media = self._db.get(MediaFile, existing_done.output_media_file_id)
                    if (
                        done_media
                        and (self._settings.data_root_dir / done_media.storage_key).is_file()
                    ):
                        jobs.append(existing_done)
                        continue

            ep = self._db.get(Episode, clip.episode_id)
            if ep is None or ep.source_media_id is None:
                raise AppError(
                    "VALIDATION_ERROR",
                    f"Clip '{clip.name}' has no source media on its episode.",
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
            source_media = self._db.get(MediaFile, ep.source_media_id)
            if source_media is None:
                raise AppError(
                    "NOT_FOUND", "Source media not found.", status_code=status.HTTP_404_NOT_FOUND
                )

            meta = source_media.extra_metadata or {}
            disp_w = int(meta.get("display_width") or source_media.width or 1280)
            disp_h = int(meta.get("display_height") or source_media.height or 720)
            target_w, target_h = compute_target_display_dimensions(
                disp_w,
                disp_h,
                preset_settings.get("max_width"),
                preset_settings.get("max_height"),
            )

            clip_meta = clip.extra_metadata or {}
            style_dict = {
                **req.style_settings.model_dump(),
                **(clip_meta.get("style_override") or {}),
            }
            style_cfg = SubtitleStyleConfig(
                font_name=str(style_dict.get("font_name", "Noto Sans")),
                font_size_pct=float(style_dict.get("font_size_pct", 4.8)),
                primary_color=str(style_dict.get("primary_color", "#FFFFFF")),
                outline_color=str(style_dict.get("outline_color", "#000000")),
                outline=float(style_dict.get("outline", 2.2)),
                shadow=float(style_dict.get("shadow", 1.0)),
                alignment=int(style_dict.get("alignment", 2)),
                margin_v_pct=float(style_dict.get("margin_v_pct", 5.5)),
            )

            rebased = rebase_entries_for_clip(entries, clip.start_ms, clip.end_ms)
            total_parts = max(1, total_by_ep.get(ep.id, 1))
            part_tpl = project.part_label_template or "Phần {part}/{total}"
            part_label_text = (
                part_tpl.format(part=clip.part_index, total=total_parts)
                if req.burn_part_label
                else None
            )

            export_id = uuid.uuid4()
            ass_key = f"projects/{project_id}/exports/{export_id}.ass"
            ass_path = (self._settings.data_root_dir / ass_key).resolve()
            ass_path.parent.mkdir(parents=True, exist_ok=True)
            ass_path.write_text(
                render_ass(
                    rebased,
                    display_width=target_w,
                    display_height=target_h,
                    style=style_cfg,
                    part_label=part_label_text,
                    part_label_duration_ms=min(4000, max(1000, clip.end_ms - clip.start_ms)),
                ),
                encoding="utf-8-sig",
            )

            container = str(preset_settings.get("container") or req.container)
            name_tpl = project.naming_template or "{series} - Tập {ep} - Phần {part}.{ext}"
            raw_name = name_tpl.format(
                series=project.series_title or project.name,
                ep=ep.episode_index + 1,
                part=clip.part_index,
                total=total_parts,
                title=clip.title or clip.name,
                ext=container,
            )
            if not raw_name.lower().endswith(f".{container}"):
                raw_name = f"{raw_name}.{container}"
            safe_filename = sanitize_filename(raw_name)
            out_storage_key = (
                f"projects/{project_id}/exports/ep_{ep.episode_index + 1:03d}/"
                f"{export_id.hex[:8]}_{safe_filename}"
            )

            clip_masks = clip_meta.get("cover_regions")
            region_masks = (
                clip_masks if clip_masks else [m.model_dump() for m in req.region_masks]
            )

            job = ExportJob(
                id=export_id,
                project_id=project_id,
                clip_id=clip.id,
                preset_id=req.preset_id,
                batch_id=batch_id,
                status="queued",
                selected_track_ids=[str(tid) for tid in req.selected_track_ids],
                format="mp4",
                container=container,
                burn_mode=req.burn_mode,
                is_preview=False,
                time_range_ms={"start_ms": clip.start_ms, "end_ms": clip.end_ms},
                original_subtitle_mode=req.original_subtitle_mode,
                region_masks=region_masks,
                style_settings={
                    **style_dict,
                    "source_media_id": str(source_media.id),
                    "ass_storage_key": ass_key,
                    "output_storage_key": out_storage_key,
                    "use_nvenc": req.use_nvenc,
                    "crf": int(preset_settings.get("crf") or req.crf),
                    "max_width": preset_settings.get("max_width"),
                    "max_height": preset_settings.get("max_height"),
                    "max_fps": preset_settings.get("max_fps"),
                    "gop_s": preset_settings.get("gop_s"),
                    "audio_stream_index": req.audio_stream_index,
                },
                validation_ack=req.validation_ack,
            )
            self._db.add(job)
            jobs.append(job)
            jobs_to_enqueue.append(job)

        self._db.commit()
        for job in jobs_to_enqueue:
            self._execution.enqueue(
                "worker.export.render", kwargs={"export_id": str(job.id)}, queue="export"
            )
            self._db.refresh(job)

        return BatchExportResponse(batch_id=batch_id, jobs=jobs)

    def get_batch_status(self, batch_id: uuid.UUID) -> BatchExportStatusResponse:
        jobs = list(
            self._db.scalars(
                select(ExportJob)
                .where(ExportJob.batch_id == batch_id)
                .order_by(ExportJob.created_at.asc())
            ).all()
        )
        if not jobs:
            raise AppError(
                "NOT_FOUND", "Export batch not found.", status_code=status.HTTP_404_NOT_FOUND
            )
        return BatchExportStatusResponse(
            batch_id=batch_id,
            total=len(jobs),
            completed=sum(1 for j in jobs if j.status == "completed"),
            failed=sum(1 for j in jobs if j.status == "failed"),
            running=sum(1 for j in jobs if j.status == "running"),
            queued=sum(1 for j in jobs if j.status == "queued"),
            jobs=jobs,
        )

    def build_manifest(self, project_id: uuid.UUID) -> PublishingManifestResponse:
        project = self._get_project(project_id)
        episodes = {
            e.id: e
            for e in self._db.scalars(
                select(Episode).where(Episode.project_id == project_id)
            ).all()
        }
        clips = list(
            self._db.scalars(
                select(Clip)
                .where(Clip.project_id == project_id)
                .order_by(Clip.order_index.asc())
            ).all()
        )
        total_by_ep: dict[uuid.UUID, int] = {}
        for c in clips:
            total_by_ep[c.episode_id] = total_by_ep.get(c.episode_id, 0) + 1

        completed_jobs = list(
            self._db.scalars(
                select(ExportJob)
                .where(
                    ExportJob.project_id == project_id,
                    ExportJob.status == "completed",
                    ExportJob.clip_id.is_not(None),
                    ExportJob.output_media_file_id.is_not(None),
                )
                .order_by(ExportJob.completed_at.desc())
            ).all()
        )
        latest_job_by_clip: dict[uuid.UUID, ExportJob] = {}
        for j in completed_jobs:
            if j.clip_id and j.clip_id not in latest_job_by_clip:
                latest_job_by_clip[j.clip_id] = j

        presets = {
            p.id: p.name for p in self._db.scalars(select(ExportPreset)).all()
        }
        post_meta_by_clip: dict[uuid.UUID, PostMetadata] = {}
        for pm in self._db.scalars(
            select(PostMetadata).where(
                PostMetadata.project_id == project_id, PostMetadata.clip_id.is_not(None)
            )
        ).all():
            if pm.clip_id:
                post_meta_by_clip[pm.clip_id] = pm

        items: list[ManifestEntry] = []
        part_tpl = project.part_label_template or "Phần {part}/{total}"
        for clip in clips:
            job = latest_job_by_clip.get(clip.id)
            if job is None or job.output_media_file_id is None:
                continue
            media = self._db.get(MediaFile, job.output_media_file_id)
            if media is None:
                continue
            ep = episodes.get(clip.episode_id)
            total_parts = max(1, total_by_ep.get(clip.episode_id, 1))
            clip_pm = post_meta_by_clip.get(clip.id)
            items.append(
                ManifestEntry(
                    clip_id=clip.id,
                    episode_index=(ep.episode_index + 1) if ep else 1,
                    episode_label=ep.label if ep else "",
                    part_index=clip.part_index,
                    total_parts=total_parts,
                    part_label=part_tpl.format(part=clip.part_index, total=total_parts),
                    clip_name=clip.title or clip.name,
                    output_filename=media.original_name,
                    storage_key=media.storage_key,
                    duration_ms=media.duration_ms,
                    width=media.width,
                    height=media.height,
                    preset_name=presets.get(job.preset_id) if job.preset_id else None,
                    rights_status=project.rights_status,
                    post_title=clip_pm.title if clip_pm else (clip.title or clip.name),
                    post_description=clip_pm.description if clip_pm else "",
                    hashtags=clip_pm.hashtags if clip_pm else [],
                )
            )

        return PublishingManifestResponse(
            project_id=project.id,
            project_name=project.name,
            series_title=project.series_title,
            rights_status=project.rights_status,
            total_files=len(items),
            items=items,
        )

    @staticmethod
    def render_manifest_csv(manifest: PublishingManifestResponse) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "clip_id",
                "episode_index",
                "episode_label",
                "part_index",
                "total_parts",
                "part_label",
                "clip_name",
                "output_filename",
                "storage_key",
                "duration_ms",
                "width",
                "height",
                "preset_name",
                "rights_status",
                "post_title",
                "post_description",
                "hashtags",
            ]
        )
        for item in manifest.items:
            writer.writerow(
                [
                    str(item.clip_id),
                    item.episode_index,
                    item.episode_label,
                    item.part_index,
                    item.total_parts,
                    item.part_label,
                    item.clip_name,
                    item.output_filename,
                    item.storage_key,
                    item.duration_ms or "",
                    item.width or "",
                    item.height or "",
                    item.preset_name or "",
                    item.rights_status,
                    item.post_title,
                    item.post_description,
                    " ".join(item.hashtags),
                ]
            )
        return buf.getvalue()
