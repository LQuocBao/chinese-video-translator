from __future__ import annotations

import re
import subprocess
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import (
    Clip,
    Episode,
    MediaFile,
    Project,
    SplitRun,
    SubtitleEntry,
    SubtitleTrack,
)
from app.schemas.series import AutoSplitRequest, BulkClipReviewRequest

ALGORITHM_VERSION = "split_algo_v1.0"
_SILENCE_END_RE = re.compile(
    r"silence_end:\s*([0-9]+(?:\.[0-9]+)?)\s*\|\s*silence_duration:\s*([0-9]+(?:\.[0-9]+)?)"
)
_SCDET_RE = re.compile(r"lavfi\.scd\.time:\s*([0-9]+(?:\.[0-9]+)?)")


@dataclass(frozen=True)
class SubtitleSpan:
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class ProposedClip:
    start_ms: int
    end_ms: int
    part_index: int
    flags: list[str] = field(default_factory=list)
    boundary_info: dict[str, Any] = field(default_factory=dict)


def detect_media_boundary_signals(
    video_path: Path, *, ffmpeg_bin: str = "ffmpeg"
) -> tuple[list[int], list[int], dict[str, str]]:
    """Run FFmpeg silencedetect + scdet to extract silence midpoints and scene cuts (ms)."""
    silences_ms: list[int] = []
    scenes_ms: list[int] = []
    meta = {
        "detector_name": "ffmpeg_silencedetect_scdet",
        "detector_version": "ffmpeg",
    }
    if not video_path.is_file():
        return silences_ms, scenes_ms, meta

    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-hide_banner",
                "-i",
                str(video_path),
                "-af",
                "silencedetect=noise=-32dB:d=0.5",
                "-vf",
                "scdet=t=12",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        stderr = proc.stderr or ""
        for m in _SILENCE_END_RE.finditer(stderr):
            end_s = float(m.group(1))
            dur_s = float(m.group(2))
            mid_ms = max(0, int(round((end_s - dur_s / 2.0) * 1000)))
            silences_ms.append(mid_ms)
        for m in _SCDET_RE.finditer(stderr):
            scenes_ms.append(max(0, int(round(float(m.group(1)) * 1000))))
    except (OSError, subprocess.SubprocessError):
        pass
    return sorted(set(silences_ms)), sorted(set(scenes_ms)), meta


def _cuts_any_entry(cut_ms: int, entries: list[SubtitleSpan]) -> bool:
    return any(e.start_ms < cut_ms < e.end_ms for e in entries)


def compute_split_proposals(
    *,
    duration_ms: int,
    entries: list[SubtitleSpan],
    silence_points_ms: list[int] | None = None,
    scene_cuts_ms: list[int] | None = None,
    min_ms: int = 45_000,
    target_ms: int = 75_000,
    max_ms: int = 120_000,
    padding_ms: int = 300,
    detector_meta: dict[str, str] | None = None,
) -> list[ProposedClip]:
    """Deterministic auto-split that never cuts through a subtitle entry unless forced."""
    if duration_ms <= 0:
        return []

    ordered = sorted(entries, key=lambda e: (e.start_ms, e.end_ms))
    silences = sorted(set(silence_points_ms or []))
    scenes = sorted(set(scene_cuts_ms or []))
    det = detector_meta or {
        "detector_name": "utterance_pauses",
        "detector_version": ALGORITHM_VERSION,
    }

    # Precompute candidate boundary points: (timestamp_ms, signal_type, bonus_ms)
    candidates: list[tuple[int, str, int]] = []
    for idx, entry in enumerate(ordered):
        if idx + 1 < len(ordered):
            nxt = ordered[idx + 1]
            gap = nxt.start_ms - entry.end_ms
            if gap >= 0:
                if gap >= 600:
                    mid = entry.end_ms + gap // 2
                    candidates.append((mid, "utterance_pause", 2000))
                safe_edge = entry.end_ms + min(padding_ms, gap // 2)
                candidates.append((safe_edge, "subtitle_boundary", 500))
        else:
            candidates.append(
                (min(duration_ms, entry.end_ms + padding_ms), "subtitle_boundary", 500)
            )

    for s in silences:
        if not _cuts_any_entry(s, ordered):
            candidates.append((s, "vad_silence", 3000))
    for sc in scenes:
        if not _cuts_any_entry(sc, ordered):
            candidates.append((sc, "scene_cut", 5000))

    proposals: list[ProposedClip] = []
    cursor_ms = 0
    part_idx = 1

    while cursor_ms < duration_ms:
        remaining = duration_ms - cursor_ms
        if remaining <= max_ms:
            flags: list[str] = []
            if remaining < min_ms and (len(proposals) > 0 or duration_ms < min_ms):
                flags.append("BELOW_MIN_DURATION")
            proposals.append(
                ProposedClip(
                    start_ms=cursor_ms,
                    end_ms=duration_ms,
                    part_index=part_idx,
                    flags=flags,
                    boundary_info={
                        "reason": "episode_end",
                        "signal": "end_of_media",
                        **det,
                    },
                )
            )
            break

        win_min = cursor_ms + min_ms
        win_max = min(duration_ms, cursor_ms + max_ms)
        ideal = cursor_ms + target_ms

        in_window = [
            (ts, sig, bonus)
            for (ts, sig, bonus) in candidates
            if win_min <= ts <= win_max and not _cuts_any_entry(ts, ordered)
        ]

        if in_window:
            best_ts, best_sig, _ = min(
                in_window, key=lambda item: (abs(item[0] - ideal) - item[2], item[0])
            )
            proposals.append(
                ProposedClip(
                    start_ms=cursor_ms,
                    end_ms=best_ts,
                    part_index=part_idx,
                    flags=[],
                    boundary_info={
                        "reason": "optimal_signal_near_target",
                        "signal": best_sig,
                        "target_ms": target_ms,
                        **det,
                    },
                )
            )
            cursor_ms = best_ts
            part_idx += 1
            continue

        # Fallback: no valid candidate inside [min_ms, max_ms].
        # Pick the first non-cutting entry boundary >= win_min, else clamp at win_max.
        after_boundaries = sorted(
            {
                e.end_ms
                for e in ordered
                if e.end_ms >= win_min and not _cuts_any_entry(e.end_ms, ordered)
            }
        )
        if after_boundaries:
            cut_ts = min(duration_ms, after_boundaries[0])
            flags = ["EXCEEDS_MAX_DURATION"] if (cut_ts - cursor_ms) > max_ms else []
            reason = "extended_to_avoid_subtitle_cut"
        else:
            cut_ts = min(duration_ms, cursor_ms + target_ms)
            flags = ["NO_GAP_IN_WINDOW"]
            if _cuts_any_entry(cut_ts, ordered):
                flags.append("CUTS_SUBTITLE")
            reason = "forced_target_cut"

        proposals.append(
            ProposedClip(
                start_ms=cursor_ms,
                end_ms=cut_ts,
                part_index=part_idx,
                flags=flags,
                boundary_info={"reason": reason, "signal": "fallback", **det},
            )
        )
        cursor_ms = cut_ts
        part_idx += 1

    return proposals


class SplitterService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings

    def auto_split_episode(
        self, episode_id: uuid.UUID, req: AutoSplitRequest
    ) -> tuple[SplitRun, list[Clip]]:
        ep = self._db.get(Episode, episode_id)
        if ep is None:
            raise AppError(
                "NOT_FOUND", "Episode not found.", status_code=status.HTTP_404_NOT_FOUND
            )
        if req.min_ms > req.target_ms or req.target_ms > req.max_ms:
            raise AppError(
                "VALIDATION_ERROR",
                "Must satisfy min_ms <= target_ms <= max_ms.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        duration_ms = ep.duration_ms or 0
        src_media = self._db.get(MediaFile, ep.source_media_id) if ep.source_media_id else None
        if duration_ms <= 0 and src_media and src_media.duration_ms:
            duration_ms = src_media.duration_ms
        if duration_ms <= 0:
            raise AppError(
                "VALIDATION_ERROR",
                f"Episode '{ep.label}' has no duration_ms; import media first.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        track_ids = list(
            self._db.scalars(
                select(SubtitleTrack.id).where(SubtitleTrack.episode_id == ep.id)
            ).all()
        )
        spans: list[SubtitleSpan] = []
        if track_ids:
            entries = list(
                self._db.scalars(
                    select(SubtitleEntry)
                    .where(
                        SubtitleEntry.track_id.in_(track_ids),
                        SubtitleEntry.deleted_at.is_(None),
                        SubtitleEntry.status != "ignored",
                    )
                    .order_by(SubtitleEntry.start_ms.asc())
                ).all()
            )
            spans = [SubtitleSpan(start_ms=e.start_ms, end_ms=e.end_ms) for e in entries]

        silences_ms: list[int] = []
        scenes_ms: list[int] = []
        det_meta = {"detector_name": "utterance_pauses", "detector_version": ALGORITHM_VERSION}
        if req.detect_media_signals and src_media is not None:
            src_path = (self._settings.data_root_dir / src_media.storage_key).resolve()
            silences_ms, scenes_ms, det_meta = detect_media_boundary_signals(
                src_path, ffmpeg_bin=self._settings.ffmpeg_bin
            )

        proposals = compute_split_proposals(
            duration_ms=duration_ms,
            entries=spans,
            silence_points_ms=silences_ms,
            scene_cuts_ms=scenes_ms,
            min_ms=req.min_ms,
            target_ms=req.target_ms,
            max_ms=req.max_ms,
            padding_ms=req.padding_ms,
            detector_meta=det_meta,
        )

        if req.replace_proposed:
            self._db.execute(
                delete(Clip).where(
                    Clip.episode_id == ep.id,
                    Clip.source == "auto_split",
                    Clip.review_status == "proposed",
                )
            )

        max_order = self._db.scalar(
            select(func.coalesce(func.max(Clip.order_index), -1)).where(
                Clip.project_id == ep.project_id
            )
        )
        base_order = int(max_order if max_order is not None else -1) + 1

        split_run = SplitRun(
            project_id=ep.project_id,
            episode_id=ep.id,
            settings=req.model_dump(),
            algorithm_version=ALGORITHM_VERSION,
            summary={
                "proposed_count": len(proposals),
                "flagged_count": sum(1 for p in proposals if p.flags),
                "silence_signals": len(silences_ms),
                "scene_signals": len(scenes_ms),
                **det_meta,
            },
        )
        self._db.add(split_run)
        self._db.flush()

        created_clips: list[Clip] = []
        total_parts = len(proposals)
        for idx, prop in enumerate(proposals):
            clip = Clip(
                project_id=ep.project_id,
                episode_id=ep.id,
                name=f"{ep.label} - Phần {prop.part_index}/{total_parts}",
                title=f"{ep.label} - Phần {prop.part_index}/{total_parts}",
                start_ms=prop.start_ms,
                end_ms=prop.end_ms,
                padding_start_ms=req.padding_ms if idx > 0 else 0,
                padding_end_ms=req.padding_ms if idx + 1 < total_parts else 0,
                order_index=base_order + idx,
                part_index=prop.part_index,
                source="auto_split",
                review_status="proposed",
                boundary_info={**prop.boundary_info, "split_run_id": str(split_run.id)},
                flags=prop.flags,
            )
            self._db.add(clip)
            created_clips.append(clip)

        self._db.commit()
        self._db.refresh(split_run)
        for c in created_clips:
            self._db.refresh(c)
        return split_run, created_clips

    def auto_split_project(
        self, project_id: uuid.UUID, req: AutoSplitRequest
    ) -> tuple[list[SplitRun], list[Clip]]:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError("NOT_FOUND", "Project not found.", status_code=status.HTTP_404_NOT_FOUND)
        eps = list(
            self._db.scalars(
                select(Episode)
                .where(Episode.project_id == project_id)
                .order_by(Episode.episode_index.asc())
            ).all()
        )
        all_runs: list[SplitRun] = []
        all_clips: list[Clip] = []
        for ep in eps:
            if ep.duration_ms and ep.duration_ms > 0:
                run, clips = self.auto_split_episode(ep.id, req)
                all_runs.append(run)
                all_clips.extend(clips)
        return all_runs, all_clips

    def bulk_review_clips(
        self, project_id: uuid.UUID, req: BulkClipReviewRequest
    ) -> list[Clip]:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError("NOT_FOUND", "Project not found.", status_code=status.HTTP_404_NOT_FOUND)
        clips = list(
            self._db.scalars(
                select(Clip)
                .where(Clip.project_id == project_id, Clip.id.in_(req.clip_ids))
                .order_by(Clip.order_index.asc())
            ).all()
        )
        for c in clips:
            c.review_status = req.review_status
        self._db.commit()
        for c in clips:
            self._db.refresh(c)
        return clips
