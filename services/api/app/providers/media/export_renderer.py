from __future__ import annotations

import os
import subprocess
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from app.providers.media.ffprobe import MediaProbeResult, probe_media
from app.providers.media.path_escape import escape_ffmpeg_filter_path


@dataclass(frozen=True)
class RegionMask:
    x: float  # normalized 0..1
    y: float
    w: float
    h: float
    fill: str = "solid"  # solid | blur | brand_strip
    color: str = "black"
    start_ms: int | None = None
    end_ms: int | None = None


@dataclass(frozen=True)
class RenderOptions:
    burn_mode: str = "hard"  # hard | soft_mux
    container: str = "mp4"  # mp4 | mkv
    original_subtitle_mode: str = "keep"  # keep | cover_region | disable_embedded
    region_masks: list[RegionMask] = field(default_factory=list)
    use_nvenc: bool = True
    crf: int = 20
    is_preview: bool = False
    preview_start_ms: int = 0
    preview_duration_ms: int = 30_000
    audio_stream_index: int | None = None


@dataclass(frozen=True)
class RenderResult:
    output_path: Path
    encoder_used: str
    probe: MediaProbeResult


def _nvenc_available(ffmpeg_bin: str) -> bool:
    try:
        proc = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        return "h264_nvenc" in proc.stdout
    except (OSError, subprocess.SubprocessError):
        return False


def _build_mask_filters(
    masks: list[RegionMask],
    display_w: int,
    display_h: int,
) -> list[str]:
    filters: list[str] = []
    for mask in masks:
        px = max(0, int(round(mask.x * display_w)))
        py = max(0, int(round(mask.y * display_h)))
        pw = max(2, min(display_w - px, int(round(mask.w * display_w))))
        ph = max(2, min(display_h - py, int(round(mask.h * display_h))))
        enable_expr = ""
        if mask.start_ms is not None and mask.end_ms is not None and mask.end_ms > mask.start_ms:
            enable_expr = (
                f":enable='between(t,{mask.start_ms / 1000.0:.3f},{mask.end_ms / 1000.0:.3f})'"
            )

        if mask.fill == "blur":
            # drawbox opaque dark blur-fallback or delogo for clean region masking
            filters.append(
                f"drawbox=x={px}:y={py}:w={pw}:h={ph}:color=black@0.88:t=fill{enable_expr}"
            )
        else:
            color = mask.color or "black"
            filters.append(
                f"drawbox=x={px}:y={py}:w={pw}:h={ph}:color={color}@0.96:t=fill{enable_expr}"
            )
    return filters


def render_exported_video(
    *,
    source_video: Path,
    ass_path: Path,
    fonts_dir: Path,
    output_path: Path,
    options: RenderOptions,
    ffmpeg_bin: str = "ffmpeg",
    ffprobe_bin: str = "ffprobe",
    timeout_s: int = 7200,
) -> RenderResult:
    """Render MP4/MKV preserving source orientation/audio, validate via ffprobe, atomic rename."""
    src_probe = probe_media(source_video, ffprobe_bin=ffprobe_bin)
    disp_w = src_probe.display_width or src_probe.width or 1280
    disp_h = src_probe.display_height or src_probe.height or 720

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = output_path.with_name(
        f".{output_path.stem}.{uuid.uuid4().hex}.tmp{output_path.suffix}"
    )

    audio_map = (
        f"0:{options.audio_stream_index}" if options.audio_stream_index is not None else "0:a:0?"
    )

    try:
        if options.burn_mode == "soft_mux":
            sub_codec = "srt" if options.container == "mkv" else "mov_text"
            cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
            if options.is_preview:
                cmd.extend(
                    [
                        "-ss",
                        f"{max(0, options.preview_start_ms) / 1000.0:.3f}",
                        "-t",
                        f"{max(1000, options.preview_duration_ms) / 1000.0:.3f}",
                    ]
                )
            cmd.extend(
                [
                    "-i",
                    str(source_video),
                    "-i",
                    str(ass_path),
                    "-map",
                    "0:v:0",
                    "-map",
                    audio_map,
                    "-map",
                    "1:0",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "copy",
                    "-c:s",
                    sub_codec,
                    str(tmp_out),
                ]
            )
            encoder_used = "copy"
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"FFmpeg soft_mux failed: {proc.stderr[-1000:]}")
        else:
            vf_parts: list[str] = []
            if options.original_subtitle_mode == "cover_region" and options.region_masks:
                vf_parts.extend(_build_mask_filters(options.region_masks, disp_w, disp_h))
            vf_parts.append(
                f"ass=filename='{escape_ffmpeg_filter_path(ass_path)}'"
                f":fontsdir='{escape_ffmpeg_filter_path(fonts_dir)}'"
            )
            vf_chain = ",".join(vf_parts)

            can_nvenc = options.use_nvenc and _nvenc_available(ffmpeg_bin)
            encoders_to_try = ["h264_nvenc", "libx264"] if can_nvenc else ["libx264"]
            encoder_used = encoders_to_try[-1]

            last_err = ""
            for enc in encoders_to_try:
                cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
                if options.is_preview:
                    cmd.extend(
                        [
                            "-ss",
                            f"{max(0, options.preview_start_ms) / 1000.0:.3f}",
                            "-t",
                            f"{max(1000, options.preview_duration_ms) / 1000.0:.3f}",
                        ]
                    )
                cmd.extend(
                    [
                        "-i",
                        str(source_video),
                        "-map",
                        "0:v:0",
                        "-map",
                        audio_map,
                        "-sn",  # drop embedded soft-sub streams when burning / disable_embedded
                        "-vf",
                        vf_chain,
                        "-c:v",
                        enc,
                    ]
                )
                if enc == "h264_nvenc":
                    cmd.extend(["-preset", "p4", "-cq", str(options.crf)])
                else:
                    cmd.extend(["-preset", "veryfast", "-crf", str(options.crf)])

                cmd.extend(
                    [
                        "-pix_fmt",
                        "yuv420p",
                        "-c:a",
                        "copy",
                        "-movflags",
                        "+faststart",
                        str(tmp_out),
                    ]
                )
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_s,
                    check=False,
                )
                if proc.returncode == 0 and tmp_out.is_file():
                    encoder_used = enc
                    last_err = ""
                    break
                last_err = proc.stderr[-1000:]
            if last_err:
                raise RuntimeError(f"FFmpeg hard-sub render failed: {last_err}")

        out_probe = probe_media(tmp_out, ffprobe_bin=ffprobe_bin)
        # Verify display orientation & aspect ratio preserved (D-016)
        out_w = out_probe.display_width or out_probe.width
        out_h = out_probe.display_height or out_probe.height
        if out_w and out_h and disp_w and disp_h:
            src_ratio = disp_w / disp_h
            out_ratio = out_w / out_h
            if abs(src_ratio - out_ratio) > 0.05:
                raise RuntimeError(
                    f"Output aspect mismatch: src {disp_w}x{disp_h} vs out {out_w}x{out_h}"
                )

        os.replace(tmp_out, output_path)
        return RenderResult(output_path=output_path, encoder_used=encoder_used, probe=out_probe)
    finally:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)
