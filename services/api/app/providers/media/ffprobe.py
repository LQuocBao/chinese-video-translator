from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

from fastapi import status

from app.core.errors import AppError


@dataclass(frozen=True)
class AudioStreamInfo:
    index: int
    codec_name: str | None
    language: str | None
    channels: int | None
    sample_rate: int | None
    title: str | None = None


@dataclass(frozen=True)
class SubtitleStreamInfo:
    index: int
    codec_name: str | None
    language: str | None
    title: str | None = None


@dataclass(frozen=True)
class MediaProbeResult:
    duration_ms: int
    size_bytes: int
    width: int | None
    height: int | None
    display_width: int | None
    display_height: int | None
    rotation_deg: int
    sar: str
    frame_rate: str | None
    is_vfr: bool
    video_codec: str | None
    audio_codec: str | None
    audio_streams: list[AudioStreamInfo] = field(default_factory=list)
    subtitle_streams: list[SubtitleStreamInfo] = field(default_factory=list)
    raw_format_name: str | None = None
    video_duration_ms: int | None = None
    audio_duration_ms: int | None = None

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "display_width": self.display_width,
            "display_height": self.display_height,
            "rotation_deg": self.rotation_deg,
            "sar": self.sar,
            "is_vfr": self.is_vfr,
            "format_name": self.raw_format_name,
            "audio_streams": [
                {
                    "index": s.index,
                    "codec_name": s.codec_name,
                    "language": s.language,
                    "channels": s.channels,
                    "sample_rate": s.sample_rate,
                    "title": s.title,
                }
                for s in self.audio_streams
            ],
            "subtitle_streams": [
                {
                    "index": s.index,
                    "codec_name": s.codec_name,
                    "language": s.language,
                    "title": s.title,
                }
                for s in self.subtitle_streams
            ],
        }


def _extract_rotation(video_stream: dict[str, Any]) -> int:
    tags = video_stream.get("tags") or {}
    if "rotate" in tags:
        try:
            return int(float(tags["rotate"])) % 360
        except (ValueError, TypeError):
            pass
    for side in video_stream.get("side_data_list") or []:
        if isinstance(side, dict) and "rotation" in side:
            try:
                return int(round(float(side["rotation"]))) % 360
            except (ValueError, TypeError):
                pass
    return 0


def _compute_display_dimensions(
    width: int | None,
    height: int | None,
    rotation_deg: int,
    sar: str,
) -> tuple[int | None, int | None]:
    if not width or not height:
        return None, None
    disp_w = float(width)
    disp_h = float(height)
    if sar and ":" in sar and sar not in ("0:1", "1:1"):
        parts = sar.split(":", 1)
        try:
            num = int(parts[0])
            den = int(parts[1])
            if num > 0 and den > 0:
                disp_w = disp_w * num / den
        except ValueError:
            pass
    w_int = max(1, int(round(disp_w)))
    h_int = max(1, int(round(disp_h)))
    if rotation_deg in (90, 270):
        return h_int, w_int
    return w_int, h_int


def _parse_fps(rate_str: str | None) -> float | None:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return None
    try:
        return float(Fraction(rate_str))
    except (ValueError, ZeroDivisionError):
        return None


def probe_media(file_path: Path, ffprobe_bin: str = "ffprobe") -> MediaProbeResult:
    """Inspect a media file with ffprobe using argument arrays only."""
    if not file_path.is_file():
        raise AppError(
            "NOT_FOUND",
            "Media file does not exist.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise AppError(
            "UNSUPPORTED_MEDIA",
            f"ffprobe execution failed: {type(exc).__name__}",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    if proc.returncode != 0 or not proc.stdout.strip():
        raise AppError(
            "UNSUPPORTED_MEDIA",
            "ffprobe could not parse media file.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise AppError(
            "UNSUPPORTED_MEDIA",
            "Invalid JSON returned by ffprobe.",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    fmt = data.get("format") or {}
    streams = data.get("streams") or []

    duration_s = float(fmt.get("duration") or 0.0)
    duration_ms = max(0, int(round(duration_s * 1000)))
    size_bytes = int(fmt.get("size") or file_path.stat().st_size)

    video_stream: dict[str, Any] | None = None
    audio_streams: list[AudioStreamInfo] = []
    subtitle_streams: list[SubtitleStreamInfo] = []

    for s in streams:
        codec_type = s.get("codec_type")
        tags = s.get("tags") or {}
        if codec_type == "video" and video_stream is None:
            video_stream = s
        elif codec_type == "audio":
            audio_streams.append(
                AudioStreamInfo(
                    index=int(s["index"]),
                    codec_name=s.get("codec_name"),
                    language=tags.get("language"),
                    channels=int(s["channels"]) if s.get("channels") is not None else None,
                    sample_rate=int(s["sample_rate"]) if s.get("sample_rate") is not None else None,
                    title=tags.get("title"),
                )
            )
        elif codec_type == "subtitle":
            subtitle_streams.append(
                SubtitleStreamInfo(
                    index=int(s["index"]),
                    codec_name=s.get("codec_name"),
                    language=tags.get("language"),
                    title=tags.get("title"),
                )
            )

    if video_stream is None and not audio_streams:
        raise AppError(
            "UNSUPPORTED_MEDIA",
            "File contains neither video nor audio streams.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    width = int(video_stream["width"]) if video_stream and video_stream.get("width") else None
    height = int(video_stream["height"]) if video_stream and video_stream.get("height") else None
    rotation_deg = _extract_rotation(video_stream) if video_stream else 0
    sar = str(video_stream.get("sample_aspect_ratio") or "1:1") if video_stream else "1:1"
    display_width, display_height = _compute_display_dimensions(width, height, rotation_deg, sar)

    avg_fps_str = video_stream.get("avg_frame_rate") if video_stream else None
    r_fps_str = video_stream.get("r_frame_rate") if video_stream else None
    avg_fps = _parse_fps(avg_fps_str)
    r_fps = _parse_fps(r_fps_str)
    is_vfr = bool(avg_fps and r_fps and abs(avg_fps - r_fps) > 0.5)

    def _stream_duration_ms(stream: dict[str, Any] | None) -> int | None:
        if not stream or stream.get("duration") is None:
            return None
        try:
            return max(0, int(round(float(stream["duration"]) * 1000)))
        except (ValueError, TypeError):
            return None

    first_audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    video_duration_ms = _stream_duration_ms(video_stream)
    audio_duration_ms = _stream_duration_ms(first_audio_stream)

    return MediaProbeResult(
        duration_ms=duration_ms,
        size_bytes=size_bytes,
        width=width,
        height=height,
        display_width=display_width,
        display_height=display_height,
        rotation_deg=rotation_deg,
        sar=sar,
        frame_rate=avg_fps_str,
        is_vfr=is_vfr,
        video_codec=video_stream.get("codec_name") if video_stream else None,
        audio_codec=audio_streams[0].codec_name if audio_streams else None,
        audio_streams=audio_streams,
        subtitle_streams=subtitle_streams,
        raw_format_name=fmt.get("format_name"),
        video_duration_ms=video_duration_ms,
        audio_duration_ms=audio_duration_ms,
    )
