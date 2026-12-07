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
    clip_start_ms: int | None = None
    clip_end_ms: int | None = None
    max_width: int | None = None
    max_height: int | None = None
    max_fps: int | None = None
    gop_s: int | None = None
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


def compute_target_display_dimensions(
    disp_w: int,
    disp_h: int,
    max_width: int | None,
    max_height: int | None,
) -> tuple[int, int]:
    """Scale proportionally to fit within max_width/max_height with even dimensions (D-016)."""
    if disp_w <= 0 or disp_h <= 0:
        return 1280, 720
    scale = 1.0
    if max_width and disp_w > max_width:
        scale = min(scale, max_width / disp_w)
    if max_height and disp_h > max_height:
        scale = min(scale, max_height / disp_h)
    target_w = max(2, (int(round(disp_w * scale)) // 2) * 2)
    target_h = max(2, (int(round(disp_h * scale)) // 2) * 2)
    return target_w, target_h


def _mask_enable_expr(mask: RegionMask) -> str:
    if mask.start_ms is None or mask.end_ms is None or mask.end_ms <= mask.start_ms:
        return ""
    s = f"{mask.start_ms / 1000.0:.3f}"
    e = f"{mask.end_ms / 1000.0:.3f}"
    return f":enable='between(t,{s},{e})'"


def _mask_box_coords(mask: RegionMask, display_w: int, display_h: int) -> tuple[int, int, int, int]:
    px = max(0, min(display_w - 2, int(round(mask.x * display_w))))
    py = max(0, min(display_h - 2, int(round(mask.y * display_h))))
    pw = max(2, min(display_w - px, int(round(mask.w * display_w))))
    ph = max(2, min(display_h - py, int(round(mask.h * display_h))))
    return px, py, pw, ph


def build_video_filter_graph(
    *,
    ass_path: Path,
    fonts_dir: Path,
    display_w: int,
    display_h: int,
    target_w: int,
    target_h: int,
    sar: str,
    original_subtitle_mode: str,
    region_masks: list[RegionMask],
) -> tuple[str, str]:
    """Return (flag_name, filter_spec) using -filter_complex for blur masks or -vf otherwise."""
    active_masks = region_masks if original_subtitle_mode == "cover_region" else []
    has_blur = any(m.fill == "blur" for m in active_masks)

    base_filters: list[str] = []
    if sar and sar not in ("1:1", "0:1", ""):
        base_filters.append(f"scale={target_w}:{target_h},setsar=1")
    elif target_w != display_w or target_h != display_h:
        base_filters.append(f"scale={target_w}:{target_h}")

    ass_filter = (
        f"ass=filename='{escape_ffmpeg_filter_path(ass_path)}'"
        f":fontsdir='{escape_ffmpeg_filter_path(fonts_dir)}'"
    )

    if not has_blur:
        vf_parts = list(base_filters)
        for mask in active_masks:
            px, py, pw, ph = _mask_box_coords(mask, target_w, target_h)
            enable_expr = _mask_enable_expr(mask)
            color = mask.color or "black"
            alpha = "0.92" if mask.fill == "brand_strip" else "0.96"
            vf_parts.append(
                f"drawbox=x={px}:y={py}:w={pw}:h={ph}:color={color}@{alpha}:t=fill{enable_expr}"
            )
        vf_parts.append(ass_filter)
        return "-vf", ",".join(vf_parts)

    # Use filter_complex so blur masks crop+boxblur+overlay cleanly on top of base stream
    chains: list[str] = []
    cur = "[0:v]"
    if base_filters:
        chains.append(f"{cur}{','.join(base_filters)}[vbase]")
        cur = "[vbase]"

    for idx, mask in enumerate(active_masks):
        px, py, pw, ph = _mask_box_coords(mask, target_w, target_h)
        enable_expr = _mask_enable_expr(mask)
        nxt = f"[vm{idx}]"
        if mask.fill == "blur":
            luma_r = max(1, min(12, min(pw, ph) // 5))
            chroma_r = max(1, min(luma_r, min(pw, ph) // 6))
            chains.append(
                f"{cur}split[mbase{idx}][msrc{idx}];"
                f"[msrc{idx}]crop={pw}:{ph}:{px}:{py},"
                f"boxblur=luma_radius={luma_r}:chroma_radius={chroma_r}:luma_power=2[mblur{idx}];"
                f"[mbase{idx}][mblur{idx}]overlay={px}:{py}{enable_expr}{nxt}"
            )
        else:
            color = mask.color or "black"
            alpha = "0.92" if mask.fill == "brand_strip" else "0.96"
            chains.append(
                f"{cur}drawbox=x={px}:y={py}:w={pw}:h={ph}:color={color}@{alpha}:t=fill"
                f"{enable_expr}{nxt}"
            )
        cur = nxt

    chains.append(f"{cur}{ass_filter}[vout]")
    return "-filter_complex", ";".join(chains)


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
    target_w, target_h = compute_target_display_dimensions(
        disp_w, disp_h, options.max_width, options.max_height
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = output_path.with_name(
        f".{output_path.stem}.{uuid.uuid4().hex}.tmp{output_path.suffix}"
    )

    audio_map = (
        f"0:{options.audio_stream_index}" if options.audio_stream_index is not None else "0:a:0?"
    )

    trim_args: list[str] = []
    if options.is_preview:
        trim_args = [
            "-ss",
            f"{max(0, options.preview_start_ms) / 1000.0:.3f}",
            "-t",
            f"{max(1000, options.preview_duration_ms) / 1000.0:.3f}",
        ]
    elif (
        options.clip_start_ms is not None
        and options.clip_end_ms is not None
        and options.clip_end_ms > options.clip_start_ms
    ):
        trim_args = [
            "-ss",
            f"{max(0, options.clip_start_ms) / 1000.0:.3f}",
            "-t",
            f"{(options.clip_end_ms - max(0, options.clip_start_ms)) / 1000.0:.3f}",
        ]

    try:
        if options.burn_mode == "soft_mux":
            sub_codec = "srt" if options.container == "mkv" else "mov_text"
            cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", *trim_args]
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
                    "-avoid_negative_ts",
                    "make_zero",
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
            filter_flag, filter_spec = build_video_filter_graph(
                ass_path=ass_path,
                fonts_dir=fonts_dir,
                display_w=disp_w,
                display_h=disp_h,
                target_w=target_w,
                target_h=target_h,
                sar=src_probe.sar,
                original_subtitle_mode=options.original_subtitle_mode,
                region_masks=options.region_masks,
            )

            can_nvenc = options.use_nvenc and _nvenc_available(ffmpeg_bin)
            encoders_to_try = ["h264_nvenc", "libx264"] if can_nvenc else ["libx264"]
            encoder_used = encoders_to_try[-1]

            last_err = ""
            for enc in encoders_to_try:
                cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", *trim_args]
                cmd.extend(
                    [
                        "-i",
                        str(source_video),
                        filter_flag,
                        filter_spec,
                    ]
                )
                if filter_flag == "-filter_complex":
                    cmd.extend(["-map", "[vout]", "-map", audio_map])
                else:
                    cmd.extend(["-map", "0:v:0", "-map", audio_map])

                cmd.extend(["-sn", "-c:v", enc])
                if enc == "h264_nvenc":
                    cmd.extend(["-preset", "p4", "-cq", str(options.crf)])
                else:
                    cmd.extend(["-preset", "veryfast", "-crf", str(options.crf)])

                if options.gop_s and options.gop_s > 0:
                    cmd.extend(["-force_key_frames", f"expr:gte(t,n_forced*{options.gop_s})"])

                cmd.extend(
                    [
                        "-pix_fmt",
                        "yuv420p",
                        "-c:a",
                        "aac" if trim_args else "copy",
                        "-avoid_negative_ts",
                        "make_zero",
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

        # Verify A/V sync within 150ms when both streams report duration
        if (
            out_probe.video_duration_ms is not None
            and out_probe.audio_duration_ms is not None
            and abs(out_probe.video_duration_ms - out_probe.audio_duration_ms) > 150
        ):
            raise RuntimeError(
                f"Output A/V sync drift exceeds 150ms: "
                f"video={out_probe.video_duration_ms}ms audio={out_probe.audio_duration_ms}ms"
            )

        os.replace(tmp_out, output_path)
        return RenderResult(output_path=output_path, encoder_used=encoder_used, probe=out_probe)
    finally:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)
