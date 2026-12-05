from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from app.providers.ocr.base import GroupedOCREvent

_WS_PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)


@dataclass(frozen=True)
class ObservationRecord:
    obs_id: str
    frame_pts_ms: int
    text: str
    confidence: float
    bbox: dict[str, float]


@dataclass
class _ActiveGroup:
    start_ms: int
    end_ms: int
    texts: list[str] = field(default_factory=list)
    confidences: list[float] = field(default_factory=list)
    bboxes: list[dict[str, float]] = field(default_factory=list)
    obs_ids: list[str] = field(default_factory=list)
    frame_pts_set: set[int] = field(default_factory=set)

    @property
    def representative_text(self) -> str:
        # Pick highest-confidence / longest normalized text
        best_idx = max(
            range(len(self.texts)),
            key=lambda i: (self.confidences[i], len(self.texts[i])),
        )
        return self.texts[best_idx]

    @property
    def representative_bbox(self) -> dict[str, float]:
        n = max(1, len(self.bboxes))
        return {
            "x": round(sum(b.get("x", 0.0) for b in self.bboxes) / n, 2),
            "y": round(sum(b.get("y", 0.0) for b in self.bboxes) / n, 2),
            "w": round(sum(b.get("w", 0.0) for b in self.bboxes) / n, 2),
            "h": round(sum(b.get("h", 0.0) for b in self.bboxes) / n, 2),
        }


def _norm_text(text: str) -> str:
    return _WS_PUNCT_RE.sub("", unicodedata.normalize("NFC", text).strip().lower())


def _bbox_iou(a: dict[str, float], b: dict[str, float]) -> float:
    ax1, ay1 = a.get("x", 0.0), a.get("y", 0.0)
    ax2, ay2 = ax1 + max(0.0, a.get("w", 0.0)), ay1 + max(0.0, a.get("h", 0.0))
    bx1, by1 = b.get("x", 0.0), b.get("y", 0.0)
    bx2, by2 = bx1 + max(0.0, b.get("w", 0.0)), by1 + max(0.0, b.get("h", 0.0))

    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    if union <= 0.0:
        return 1.0
    return inter / union


def group_ocr_observations(
    observations: list[ObservationRecord],
    *,
    total_sampled_frames: int,
    frame_interval_ms: int = 1000,
    max_gap_ms: int = 1500,
    text_similarity_threshold: float = 0.80,
    min_bbox_iou: float = 0.25,
    watermark_frame_ratio: float = 0.75,
    episode_duration_ms: int | None = None,
) -> list[GroupedOCREvent]:
    """Group repeated per-frame OCR detections into display events and flag static watermarks."""
    if not observations:
        return []

    ordered = sorted(observations, key=lambda o: (o.frame_pts_ms, o.obs_id))
    active: list[_ActiveGroup] = []
    finished: list[_ActiveGroup] = []

    for obs in ordered:
        norm_obs = _norm_text(obs.text)
        if not norm_obs:
            continue

        # Flush groups that are too far behind in time
        still_active: list[_ActiveGroup] = []
        for grp in active:
            if obs.frame_pts_ms - grp.end_ms > max_gap_ms:
                finished.append(grp)
            else:
                still_active.append(grp)
        active = still_active

        # Try matching an active group by text similarity + spatial overlap
        matched: _ActiveGroup | None = None
        best_score = 0.0
        for grp in active:
            norm_grp = _norm_text(grp.representative_text)
            sim = SequenceMatcher(None, norm_grp, norm_obs).ratio()
            if sim < text_similarity_threshold:
                continue
            iou = _bbox_iou(grp.representative_bbox, obs.bbox)
            if iou < min_bbox_iou:
                continue
            score = sim * 0.7 + iou * 0.3
            if score > best_score:
                best_score = score
                matched = grp

        if matched is not None:
            matched.end_ms = max(matched.end_ms, obs.frame_pts_ms)
            matched.texts.append(obs.text.strip())
            matched.confidences.append(obs.confidence)
            matched.bboxes.append(obs.bbox)
            matched.obs_ids.append(obs.obs_id)
            matched.frame_pts_set.add(obs.frame_pts_ms)
        else:
            active.append(
                _ActiveGroup(
                    start_ms=obs.frame_pts_ms,
                    end_ms=obs.frame_pts_ms,
                    texts=[obs.text.strip()],
                    confidences=[obs.confidence],
                    bboxes=[obs.bbox],
                    obs_ids=[obs.obs_id],
                    frame_pts_set={obs.frame_pts_ms},
                )
            )

    finished.extend(active)
    finished.sort(key=lambda g: (g.start_ms, g.end_ms))

    events: list[GroupedOCREvent] = []
    for grp in finished:
        start_ms = max(0, grp.start_ms)
        end_ms = max(start_ms + max(500, frame_interval_ms), grp.end_ms + frame_interval_ms)
        if episode_duration_ms is not None and episode_duration_ms > 0:
            end_ms = min(end_ms, episode_duration_ms)
            if start_ms >= end_ms:
                start_ms = max(0, end_ms - 1)

        persistence_ratio = len(grp.frame_pts_set) / max(1, total_sampled_frames)
        is_watermark = total_sampled_frames >= 4 and persistence_ratio >= watermark_frame_ratio
        avg_conf = round(sum(grp.confidences) / max(1, len(grp.confidences)), 4)

        flags: list[str] = []
        if is_watermark:
            flags.append("static_watermark")
        if avg_conf < 0.65:
            flags.append("low_confidence")

        events.append(
            GroupedOCREvent(
                start_ms=start_ms,
                end_ms=end_ms,
                text=unicodedata.normalize("NFC", grp.representative_text),
                confidence=avg_conf,
                bbox=grp.representative_bbox,
                is_static_watermark=is_watermark,
                observation_ids=grp.obs_ids,
                flags=flags,
                metadata={
                    "observation_ids": grp.obs_ids,
                    "frame_count": len(grp.frame_pts_set),
                    "persistence_ratio": round(persistence_ratio, 3),
                },
            )
        )
    return events
