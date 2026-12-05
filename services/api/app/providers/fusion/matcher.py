from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

_WS_PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)


@dataclass(frozen=True)
class FusionEntryInput:
    entry_id: str
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True)
class FusionSuggestion:
    audio_entry_id: str
    ocr_entry_id: str
    relation: str  # likely_duplicate | related | unrelated
    similarity_score: float
    temporal_overlap_ratio: float


def _normalize(text: str) -> str:
    return _WS_PUNCT_RE.sub("", unicodedata.normalize("NFC", text).strip().lower())


def _temporal_overlap_ratio(a: FusionEntryInput, b: FusionEntryInput, tolerance_ms: int) -> float:
    inter = min(a.end_ms + tolerance_ms, b.end_ms + tolerance_ms) - max(
        a.start_ms - tolerance_ms, b.start_ms - tolerance_ms
    )
    if inter <= 0:
        return 0.0
    shorter = min(max(1, a.end_ms - a.start_ms), max(1, b.end_ms - b.start_ms))
    return min(1.0, inter / shorter)


def compute_fusion_matches(
    audio_entries: list[FusionEntryInput],
    ocr_entries: list[FusionEntryInput],
    *,
    time_tolerance_ms: int = 500,
    duplicate_threshold: float = 0.72,
    related_threshold: float = 0.40,
) -> list[FusionSuggestion]:
    """Non-destructively classify ASR vs OCR entry pairs by temporal overlap and text similarity."""
    suggestions: list[FusionSuggestion] = []
    if not audio_entries or not ocr_entries:
        return suggestions

    norm_audio = [(a, _normalize(a.text)) for a in audio_entries]
    norm_ocr = [(o, _normalize(o.text)) for o in ocr_entries]

    for ocr_item, ocr_norm in norm_ocr:
        if not ocr_norm:
            continue
        best: FusionSuggestion | None = None
        for aud_item, aud_norm in norm_audio:
            if not aud_norm:
                continue
            ov = _temporal_overlap_ratio(aud_item, ocr_item, time_tolerance_ms)
            if ov <= 0.0:
                continue
            sim = SequenceMatcher(None, aud_norm, ocr_norm).ratio()
            if ocr_norm in aud_norm or aud_norm in ocr_norm:
                sim = max(sim, 0.85)

            if sim >= duplicate_threshold and ov >= 0.30:
                relation = "likely_duplicate"
            elif sim >= related_threshold:
                relation = "related"
            else:
                continue

            cand = FusionSuggestion(
                audio_entry_id=aud_item.entry_id,
                ocr_entry_id=ocr_item.entry_id,
                relation=relation,
                similarity_score=round(sim, 4),
                temporal_overlap_ratio=round(ov, 4),
            )
            if best is None or cand.similarity_score > best.similarity_score:
                best = cand

        if best is not None:
            suggestions.append(best)
    return suggestions
