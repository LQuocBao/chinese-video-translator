from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# CJK Unified Ideographs + Extension A
_CJK_RE = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF]")


@dataclass(frozen=True)
class SubtitleStyleLimits:
    max_lines: int = 2
    max_chars_per_line: int = 42
    max_cps: float = 20.0
    min_duration_ms: int = 1000
    max_duration_ms: int = 7000
    min_gap_ms: int = 80
    suspicious_length_ratio: float = 4.5


def compute_entry_qa_flags(
    *,
    source_text: str | None,
    translated_text: str | None,
    start_ms: int,
    end_ms: int,
    prev_end_ms: int | None = None,
    next_start_ms: int | None = None,
    limits: SubtitleStyleLimits | None = None,
) -> list[str]:
    """Compute quality flags per SUBTITLE_STYLE_RULES.md without mutating text."""
    cfg = limits or SubtitleStyleLimits()
    flags: list[str] = []

    duration_ms = max(1, end_ms - start_ms)
    if duration_ms < cfg.min_duration_ms:
        flags.append("too_short")
    if duration_ms > cfg.max_duration_ms:
        flags.append("too_long_duration")

    if prev_end_ms is not None:
        gap = start_ms - prev_end_ms
        if gap < 0:
            flags.append("overlap")
        elif gap < cfg.min_gap_ms:
            flags.append("gap_small")

    if next_start_ms is not None:
        gap_next = next_start_ms - end_ms
        if gap_next < 0 and "overlap" not in flags:
            flags.append("overlap")
        elif 0 <= gap_next < cfg.min_gap_ms and "gap_small" not in flags:
            flags.append("gap_small")

    if translated_text is None or not translated_text.strip():
        flags.append("empty_translation")
        return flags

    # Normalize to NFC so Vietnamese diacritics are counted accurately in code points.
    nfc = unicodedata.normalize("NFC", translated_text.strip())
    lines = [ln.strip() for ln in nfc.splitlines() if ln.strip()]
    if len(lines) > cfg.max_lines:
        flags.append("too_many_lines")
    if any(len(ln) > cfg.max_chars_per_line for ln in lines):
        flags.append("line_too_long")

    total_chars = sum(len(ln) for ln in lines)
    cps = total_chars / (duration_ms / 1000.0)
    if cps > cfg.max_cps:
        flags.append("cps_high")

    if _CJK_RE.search(nfc):
        flags.append("untranslated")

    if source_text and source_text.strip():
        src_len = len(unicodedata.normalize("NFC", source_text.strip()))
        if (
            src_len > 0
            and (total_chars / src_len) > cfg.suspicious_length_ratio
            and total_chars > 30
        ):
            flags.append("suspicious_length")

    return flags
