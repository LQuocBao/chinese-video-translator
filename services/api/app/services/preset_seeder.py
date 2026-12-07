from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import ExportPreset, StylePreset

VERIFIED_DATE = date(2026, 12, 7)

BUILTIN_EXPORT_PRESETS: list[dict[str, Any]] = [
    {
        "name": "Source Quality (Original)",
        "source_note": "Preserves exact source resolution, aspect ratio, and orientation (D-016).",
        "verified_on": VERIFIED_DATE,
        "settings": {
            "key": "source_quality",
            "platform": "generic",
            "container": "mp4",
            "video_codec": "h264",
            "audio_codec": "aac",
            "crf": 18,
            "max_width": None,
            "max_height": None,
            "max_fps": 60,
            "max_duration_s": None,
            "max_size_mb": None,
            "faststart": True,
            "expected_orientations": ["landscape", "portrait", "square"],
            "safe_zone": {"top_pct": 5, "bottom_pct": 8, "left_pct": 4, "right_pct": 4},
        },
    },
    {
        "name": "Generic Social (1080p)",
        "source_note": (
            "Balanced H.264 + AAC MP4 for general social sharing without cropping/padding."
        ),
        "verified_on": VERIFIED_DATE,
        "settings": {
            "key": "generic_social",
            "platform": "generic",
            "container": "mp4",
            "video_codec": "h264",
            "audio_codec": "aac",
            "crf": 20,
            "max_width": 1920,
            "max_height": 1920,
            "max_fps": 60,
            "max_duration_s": None,
            "max_size_mb": 2048,
            "faststart": True,
            "expected_orientations": ["landscape", "portrait", "square"],
            "safe_zone": {"top_pct": 8, "bottom_pct": 12, "left_pct": 5, "right_pct": 5},
        },
    },
    {
        "name": "TikTok",
        "source_note": (
            "TikTok Help / Creator Center (verified 2026-12-07): MP4/MOV H.264/HEVC yuv420p, "
            "30/60fps, AAC-LC stereo; Web Studio up to 10-60 min & 4-10 GB (~287 MB iOS mobile)."
        ),
        "verified_on": VERIFIED_DATE,
        "settings": {
            "key": "tiktok",
            "platform": "tiktok",
            "container": "mp4",
            "video_codec": "h264",
            "audio_codec": "aac",
            "crf": 20,
            "max_width": 1080,
            "max_height": 1920,
            "max_fps": 60,
            "max_duration_s": 600,
            "max_size_mb": 4096,
            "mobile_warn_size_mb": 287,
            "faststart": True,
            "expected_orientations": ["portrait", "square"],
            "safe_zone": {"top_pct": 12, "bottom_pct": 22, "left_pct": 5, "right_pct": 16},
        },
    },
    {
        "name": "YouTube Shorts",
        "source_note": (
            "YouTube Help (verified 2026-12-07): MP4 H.264 High Profile +faststart yuv420p, "
            "24-60fps, AAC-LC 48kHz; max duration 180s (3 min), 9:16 or 1:1 recommended."
        ),
        "verified_on": VERIFIED_DATE,
        "settings": {
            "key": "youtube_shorts",
            "platform": "youtube_shorts",
            "container": "mp4",
            "video_codec": "h264",
            "audio_codec": "aac",
            "crf": 19,
            "max_width": 1080,
            "max_height": 1920,
            "max_fps": 60,
            "max_duration_s": 180,
            "max_size_mb": 4096,
            "faststart": True,
            "expected_orientations": ["portrait", "square"],
            "safe_zone": {"top_pct": 10, "bottom_pct": 20, "left_pct": 5, "right_pct": 15},
        },
    },
    {
        "name": "Facebook Reels",
        "source_note": (
            "Meta Business Help (verified 2026-12-07): MP4/MOV H.264 progressive 4:2:0, "
            "closed GOP 2-5s, 24-60fps CFR, AAC-LC >=128kbps; 3-90s organic target, max 4 GB."
        ),
        "verified_on": VERIFIED_DATE,
        "settings": {
            "key": "facebook_reels",
            "platform": "facebook_reels",
            "container": "mp4",
            "video_codec": "h264",
            "audio_codec": "aac",
            "crf": 20,
            "max_width": 1080,
            "max_height": 1920,
            "max_fps": 60,
            "gop_s": 2,
            "max_duration_s": 90,
            "max_size_mb": 4096,
            "faststart": True,
            "expected_orientations": ["portrait", "square"],
            "safe_zone": {"top_pct": 14, "bottom_pct": 24, "left_pct": 5, "right_pct": 15},
        },
    },
    {
        "name": "Telegram",
        "source_note": (
            "Telegram FAQ (verified 2026-12-07): MP4 H.264 + AAC with +faststart for inline "
            "streaming; up to 2 GB (Free) / 4 GB (Premium)."
        ),
        "verified_on": VERIFIED_DATE,
        "settings": {
            "key": "telegram",
            "platform": "telegram",
            "container": "mp4",
            "video_codec": "h264",
            "audio_codec": "aac",
            "crf": 20,
            "max_width": 1920,
            "max_height": 1920,
            "max_fps": 60,
            "max_duration_s": None,
            "max_size_mb": 2048,
            "faststart": True,
            "expected_orientations": ["landscape", "portrait", "square"],
            "safe_zone": {"top_pct": 6, "bottom_pct": 10, "left_pct": 4, "right_pct": 4},
        },
    },
    {
        "name": "X (Twitter)",
        "source_note": (
            "X Help Center (verified 2026-12-07): MP4/MOV H.264 High Profile yuv420p progressive, "
            "<=60fps, AAC-LC mono/stereo; Free tier max 140s & 512 MB, up to 1920x1200 / 1200x1920."
        ),
        "verified_on": VERIFIED_DATE,
        "settings": {
            "key": "x_twitter",
            "platform": "x",
            "container": "mp4",
            "video_codec": "h264",
            "audio_codec": "aac",
            "crf": 20,
            "max_width": 1920,
            "max_height": 1920,
            "max_fps": 60,
            "max_duration_s": 140,
            "max_size_mb": 512,
            "faststart": True,
            "expected_orientations": ["landscape", "portrait", "square"],
            "safe_zone": {"top_pct": 8, "bottom_pct": 14, "left_pct": 4, "right_pct": 4},
        },
    },
]

BUILTIN_STYLE_PRESETS: list[dict[str, Any]] = [
    {
        "name": "Clean White Outline",
        "orientation_hint": "all",
        "settings": {
            "font_name": "Noto Sans",
            "font_size_pct": 4.8,
            "primary_color": "#FFFFFF",
            "outline_color": "#000000",
            "outline": 2.2,
            "shadow": 1.0,
            "alignment": 2,
            "margin_v_pct": 6.0,
        },
    },
    {
        "name": "High Contrast Yellow",
        "orientation_hint": "all",
        "settings": {
            "font_name": "Be Vietnam Pro",
            "font_size_pct": 5.0,
            "primary_color": "#FFE066",
            "outline_color": "#000000",
            "outline": 2.8,
            "shadow": 1.4,
            "alignment": 2,
            "margin_v_pct": 7.0,
        },
    },
    {
        "name": "Minimal Cinematic",
        "orientation_hint": "landscape",
        "settings": {
            "font_name": "Noto Sans",
            "font_size_pct": 4.2,
            "primary_color": "#F8FAFC",
            "outline_color": "#111827",
            "outline": 1.8,
            "shadow": 0.8,
            "alignment": 2,
            "margin_v_pct": 5.0,
        },
    },
    {
        "name": "Social Safe-Zone (Portrait)",
        "orientation_hint": "portrait",
        "settings": {
            "font_name": "Be Vietnam Pro",
            "font_size_pct": 4.4,
            "primary_color": "#FFFFFF",
            "outline_color": "#000000",
            "outline": 2.6,
            "shadow": 1.2,
            "alignment": 2,
            "margin_v_pct": 22.0,
        },
    },
]


def ensure_builtin_presets(db: Session) -> None:
    """Idempotently seed built-in ExportPreset and StylePreset rows."""
    existing_export = {
        row.name: row
        for row in db.scalars(select(ExportPreset).where(ExportPreset.scope == "builtin")).all()
    }
    changed = False
    for spec in BUILTIN_EXPORT_PRESETS:
        if spec["name"] not in existing_export:
            db.add(
                ExportPreset(
                    name=spec["name"],
                    scope="builtin",
                    settings=spec["settings"],
                    source_note=spec["source_note"],
                    verified_on=spec["verified_on"],
                )
            )
            changed = True

    existing_style = {
        row.name: row
        for row in db.scalars(select(StylePreset).where(StylePreset.scope == "builtin")).all()
    }
    for spec in BUILTIN_STYLE_PRESETS:
        if spec["name"] not in existing_style:
            db.add(
                StylePreset(
                    name=spec["name"],
                    scope="builtin",
                    orientation_hint=spec["orientation_hint"],
                    settings=spec["settings"],
                )
            )
            changed = True

    if changed:
        db.commit()
