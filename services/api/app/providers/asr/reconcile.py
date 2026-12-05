from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from difflib import SequenceMatcher

from app.providers.asr.base import ASROptions, ASRSegment

_KNOWN_HALLUCINATION_PATTERNS: tuple[str, ...] = (
    "中文字幕小組",
    "中文字幕小组",
    "字幕由",
    "请不吝点赞",
    "請不吝點讚",
    "谢谢观看",
    "謝謝觀看",
    "感谢观看",
    "感謝觀看",
    "字幕提供",
    "subtitles by",
)

_PUNCT_SPACE_RE = re.compile(r"[\s\W_]+", re.UNICODE)


def plan_audio_chunks(
    duration_ms: int,
    *,
    chunk_ms: int = 45_000,
    overlap_ms: int = 3_000,
) -> list[tuple[int, int, int]]:
    """Build deterministic (segment_index, start_ms, end_ms) chunk windows with overlap."""
    if duration_ms <= 0:
        return []
    if chunk_ms <= 0:
        raise ValueError("chunk_ms must be positive")
    if overlap_ms < 0 or overlap_ms >= chunk_ms:
        raise ValueError("overlap_ms must satisfy 0 <= overlap_ms < chunk_ms")

    if duration_ms <= chunk_ms:
        return [(0, 0, duration_ms)]

    chunks: list[tuple[int, int, int]] = []
    step = chunk_ms - overlap_ms
    idx = 0
    start = 0
    while start < duration_ms:
        end = min(duration_ms, start + chunk_ms)
        if end > start:
            chunks.append((idx, start, end))
            idx += 1
        if end >= duration_ms:
            break
        start += step
    return chunks


def normalize_text_for_match(text: str) -> str:
    nfc = unicodedata.normalize("NFC", text).strip().lower()
    return _PUNCT_SPACE_RE.sub("", nfc)


def detect_asr_flags(
    text: str,
    *,
    avg_logprob: float | None,
    no_speech_prob: float | None,
    options: ASROptions,
) -> list[str]:
    flags: list[str] = []
    cleaned = text.strip()
    if no_speech_prob is not None and no_speech_prob >= options.no_speech_threshold:
        flags.append("low_confidence")
    if (
        avg_logprob is not None
        and avg_logprob <= options.avg_logprob_threshold
        and "low_confidence" not in flags
    ):
        flags.append("low_confidence")

    lowered = cleaned.lower()
    if any(pat.lower() in lowered for pat in _KNOWN_HALLUCINATION_PATTERNS):
        flags.append("suspected_hallucination")
    elif len(cleaned) >= 12 and len(set(cleaned)) <= 2:
        # Repetition loop hallucination (e.g. "啊啊啊啊啊啊啊啊啊啊啊啊")
        flags.append("suspected_hallucination")
    return flags


def to_absolute_segment(
    *,
    chunk_index: int,
    chunk_start_ms: int,
    rel_start_s: float,
    rel_end_s: float,
    episode_duration_ms: int | None,
    text: str,
    avg_logprob: float | None = None,
    no_speech_prob: float | None = None,
    options: ASROptions | None = None,
) -> ASRSegment:
    """Convert chunk-relative seconds to episode-absolute integer milliseconds."""
    opts = options or ASROptions()
    abs_start = max(0, chunk_start_ms + int(round(rel_start_s * 1000)))
    abs_end = max(abs_start + 1, chunk_start_ms + int(round(rel_end_s * 1000)))
    if episode_duration_ms is not None and episode_duration_ms > 0:
        abs_end = min(abs_end, episode_duration_ms)
        if abs_start >= abs_end:
            abs_start = max(0, abs_end - 1)

    confidence: float | None = None
    if no_speech_prob is not None:
        confidence = round(max(0.0, min(1.0, 1.0 - no_speech_prob)), 4)

    flags = detect_asr_flags(
        text,
        avg_logprob=avg_logprob,
        no_speech_prob=no_speech_prob,
        options=opts,
    )
    return ASRSegment(
        start_ms=abs_start,
        end_ms=abs_end,
        text=unicodedata.normalize("NFC", text.strip()),
        avg_logprob=avg_logprob,
        no_speech_prob=no_speech_prob,
        confidence=confidence,
        chunk_index=chunk_index,
        flags=flags,
        metadata={"source_chunks": [chunk_index]},
    )


def _overlap_ratio(a: ASRSegment, b: ASRSegment) -> float:
    inter = min(a.end_ms, b.end_ms) - max(a.start_ms, b.start_ms)
    if inter <= 0:
        return 0.0
    shorter = min(a.end_ms - a.start_ms, b.end_ms - b.start_ms)
    return inter / max(1, shorter)


def reconcile_chunk_segments(
    segments: list[ASRSegment],
    *,
    min_overlap_ratio: float = 0.45,
    min_text_similarity: float = 0.78,
) -> list[ASRSegment]:
    """Deduplicate overlapping boundary segments across adjacent chunks while keeping provenance."""
    if not segments:
        return []

    ordered = sorted(segments, key=lambda s: (s.start_ms, s.end_ms, s.chunk_index))
    reconciled: list[ASRSegment] = []

    for seg in ordered:
        if not seg.text.strip():
            continue
        if not reconciled:
            reconciled.append(seg)
            continue

        prev = reconciled[-1]
        is_cross_chunk = prev.chunk_index != seg.chunk_index
        ov_ratio = _overlap_ratio(prev, seg)

        if is_cross_chunk and ov_ratio >= min_overlap_ratio:
            norm_prev = normalize_text_for_match(prev.text)
            norm_curr = normalize_text_for_match(seg.text)
            sim = (
                SequenceMatcher(None, norm_prev, norm_curr).ratio()
                if (norm_prev or norm_curr)
                else 1.0
            )
            is_contained = bool(
                norm_prev and norm_curr and (norm_prev in norm_curr or norm_curr in norm_prev)
            )
            if sim >= min_text_similarity or is_contained:
                # Keep the richer/longer text and preserve provenance from both chunks.
                winner = seg if len(norm_curr) > len(norm_prev) else prev
                merged_chunks = sorted(
                    set(prev.metadata.get("source_chunks", [prev.chunk_index]))
                    | set(seg.metadata.get("source_chunks", [seg.chunk_index]))
                )
                merged_flags = sorted(set(prev.flags) | set(seg.flags))
                merged_meta = {**winner.metadata, "source_chunks": merged_chunks}
                reconciled[-1] = replace(
                    winner,
                    start_ms=min(prev.start_ms, seg.start_ms),
                    end_ms=max(prev.end_ms, seg.end_ms),
                    flags=merged_flags,
                    metadata=merged_meta,
                )
                continue

        reconciled.append(seg)

    return reconciled
