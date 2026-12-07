from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from app.providers.subtitles.qa_flags import SubtitleStyleLimits


@dataclass(frozen=True)
class ExportEntry:
    start_ms: int
    end_ms: int
    text: str
    track_type: str = "dialogue"  # dialogue | on_screen_text | embedded_source


@dataclass(frozen=True)
class SubtitleStyleConfig:
    font_name: str = "Noto Sans"
    font_size_pct: float = 4.8  # % of display height
    primary_color: str = "&H00FFFFFF"
    outline_color: str = "&H00000000"
    back_color: str = "&H80000000"
    bold: bool = False
    italic: bool = False
    outline: float = 2.2
    shadow: float = 1.0
    alignment: int = 2  # bottom-center
    margin_l_pct: float = 4.0
    margin_r_pct: float = 4.0
    margin_v_pct: float = 5.5
    ocr_alignment: int = 8  # top-center so OCR never collides with dialogue
    ocr_margin_v_pct: float = 5.0


def _format_srt_ts(ms: int) -> str:
    ms = max(0, ms)
    h = ms // 3_600_000
    rem = ms % 3_600_000
    m = rem // 60_000
    rem %= 60_000
    s = rem // 1000
    rem %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"


def _format_ass_ts(ms: int) -> str:
    ms = max(0, ms)
    h = ms // 3_600_000
    rem = ms % 3_600_000
    m = rem // 60_000
    rem %= 60_000
    s = rem // 1000
    cs = (rem % 1000) // 10
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _hex_to_ass_color(value: str, default: str) -> str:
    v = value.strip()
    if v.startswith("&H"):
        return v
    if v.startswith("#") and len(v) == 7:
        # #RRGGBB -> &H00BBGGRR
        r, g, b = v[1:3], v[3:5], v[5:7]
        return f"&H00{b.upper()}{g.upper()}{r.upper()}"
    return default


def resolve_overlap_entries(entries: list[ExportEntry]) -> list[ExportEntry]:
    """Explicitly resolve overlaps inside a track by clamping or stacking per schema policy."""
    ordered = sorted(entries, key=lambda e: (e.start_ms, e.end_ms))
    resolved: list[ExportEntry] = []
    for item in ordered:
        text = unicodedata.normalize("NFC", item.text.strip())
        if not text or item.end_ms <= item.start_ms:
            continue
        if resolved and resolved[-1].track_type == item.track_type:
            prev = resolved[-1]
            if item.start_ms < prev.end_ms:
                # Stack if nearly simultaneous (< 250ms apart), else clamp previous end_ms
                if abs(item.start_ms - prev.start_ms) < 250:
                    merged_text = f"{prev.text}\n{text}"
                    resolved[-1] = ExportEntry(
                        start_ms=prev.start_ms,
                        end_ms=max(prev.end_ms, item.end_ms),
                        text=merged_text,
                        track_type=prev.track_type,
                    )
                    continue
                if item.start_ms > prev.start_ms:
                    resolved[-1] = ExportEntry(
                        start_ms=prev.start_ms,
                        end_ms=item.start_ms,
                        text=prev.text,
                        track_type=prev.track_type,
                    )
        resolved.append(
            ExportEntry(
                start_ms=item.start_ms,
                end_ms=item.end_ms,
                text=text,
                track_type=item.track_type,
            )
        )
    return resolved


def rebase_entries_for_clip(
    entries: list[ExportEntry],
    clip_start_ms: int,
    clip_end_ms: int,
) -> list[ExportEntry]:
    """Filter and rebase subtitle entries to a 0-based clip timeline [0, clip_end - clip_start]."""
    if clip_end_ms <= clip_start_ms:
        return []
    rebased: list[ExportEntry] = []
    for item in entries:
        if item.end_ms <= clip_start_ms or item.start_ms >= clip_end_ms:
            continue
        new_start = max(0, item.start_ms - clip_start_ms)
        new_end = min(clip_end_ms, item.end_ms) - clip_start_ms
        if new_end <= new_start:
            continue
        rebased.append(
            ExportEntry(
                start_ms=new_start,
                end_ms=new_end,
                text=item.text,
                track_type=item.track_type,
            )
        )
    return rebased


def render_srt(entries: list[ExportEntry]) -> str:
    clean = resolve_overlap_entries(entries)
    blocks: list[str] = []
    for idx, item in enumerate(clean, start=1):
        blocks.append(
            f"{idx}\n{_format_srt_ts(item.start_ms)} --> {_format_srt_ts(item.end_ms)}\n{item.text}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def render_ass(
    entries: list[ExportEntry],
    *,
    display_width: int = 1280,
    display_height: int = 720,
    style: SubtitleStyleConfig | None = None,
    part_label: str | None = None,
    part_label_duration_ms: int = 4000,
) -> str:
    cfg = style or SubtitleStyleConfig()
    play_x = max(2, display_width)
    play_y = max(2, display_height)
    # Orientation-aware sizing: scale font against the shorter display dimension so
    # portrait (9:16) and square (1:1) videos do not get oversized text.
    ref_dim = min(play_x, play_y)
    font_px = max(16, int(round(ref_dim * (cfg.font_size_pct / 100.0))))
    ocr_font_px = max(14, int(round(font_px * 0.88)))
    margin_l = max(8, int(round(play_x * (cfg.margin_l_pct / 100.0))))
    margin_r = max(8, int(round(play_x * (cfg.margin_r_pct / 100.0))))
    margin_v = max(12, int(round(play_y * (cfg.margin_v_pct / 100.0))))
    ocr_margin_v = max(10, int(round(play_y * (cfg.ocr_margin_v_pct / 100.0))))

    primary = _hex_to_ass_color(cfg.primary_color, "&H00FFFFFF")
    outline_c = _hex_to_ass_color(cfg.outline_color, "&H00000000")
    back_c = _hex_to_ass_color(cfg.back_color, "&H80000000")
    bold_flag = -1 if cfg.bold else 0
    italic_flag = -1 if cfg.italic else 0

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_x}\n"
        f"PlayResY: {play_y}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Dialogue,{cfg.font_name},{font_px},{primary},&H000000FF,{outline_c},{back_c},"
        f"{bold_flag},{italic_flag},0,0,100,100,0,0,1,{cfg.outline},{cfg.shadow},"
        f"{cfg.alignment},{margin_l},{margin_r},{margin_v},1\n"
        f"Style: OnScreen,{cfg.font_name},{ocr_font_px},&H0066E8FF,&H000000FF,{outline_c},{back_c},"
        f"-1,0,0,0,100,100,0,0,1,{cfg.outline},{cfg.shadow},"
        f"{cfg.ocr_alignment},{margin_l},{margin_r},{ocr_margin_v},1\n"
        f"Style: PartLabel,{cfg.font_name},{max(14, int(round(font_px * 0.78)))},"
        f"&H00FFFFFF,&H000000FF,{outline_c},&H99000000,-1,0,0,0,100,100,0,0,3,2,0,9,"
        f"{margin_l},{margin_r},{max(16, int(round(play_y * 0.04)))},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    clean = resolve_overlap_entries(entries)
    lines: list[str] = []
    if part_label and part_label.strip():
        lbl = unicodedata.normalize("NFC", part_label.strip())
        lines.append(
            f"Dialogue: 2,{_format_ass_ts(0)},{_format_ass_ts(max(1000, part_label_duration_ms))},"
            f"PartLabel,,0,0,0,,{lbl}"
        )
    for item in clean:
        style_name = "OnScreen" if item.track_type == "on_screen_text" else "Dialogue"
        layer = 1 if style_name == "OnScreen" else 0
        ass_text = item.text.replace("\r\n", "\n").replace("\n", "\\N")
        lines.append(
            f"Dialogue: {layer},{_format_ass_ts(item.start_ms)},{_format_ass_ts(item.end_ms)},"
            f"{style_name},,0,0,0,,{ass_text}"
        )
    return header + "\n".join(lines) + ("\n" if lines else "")


def default_style_dict() -> dict[str, object]:
    cfg = SubtitleStyleConfig()
    limits = SubtitleStyleLimits()
    return {
        "font_name": cfg.font_name,
        "font_size_pct": cfg.font_size_pct,
        "primary_color": "#FFFFFF",
        "outline_color": "#000000",
        "outline": cfg.outline,
        "shadow": cfg.shadow,
        "alignment": cfg.alignment,
        "margin_v_pct": cfg.margin_v_pct,
        "max_lines": limits.max_lines,
        "max_chars_per_line": limits.max_chars_per_line,
    }
