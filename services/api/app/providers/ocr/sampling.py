from __future__ import annotations

import re
import subprocess
from pathlib import Path

from app.providers.ocr.base import PROFILE_FPS, OCRProfile, ROIBox, ROIMode, SampledFrame

_PTS_TIME_RE = re.compile(r"pts_time:\s*([0-9]+(?:\.[0-9]+)?)")


def resolve_roi_box(roi_mode: ROIMode, custom_roi: ROIBox | None = None) -> ROIBox:
    if roi_mode == "bottom_band":
        return ROIBox(x=0.0, y=0.68, w=1.0, h=0.32)
    if roi_mode == "custom" and custom_roi is not None:
        x = max(0.0, min(1.0, custom_roi.x))
        y = max(0.0, min(1.0, custom_roi.y))
        w = max(0.01, min(1.0 - x, custom_roi.w))
        h = max(0.01, min(1.0 - y, custom_roi.h))
        return ROIBox(x=x, y=y, w=w, h=h)
    return ROIBox(x=0.0, y=0.0, w=1.0, h=1.0)


def sample_frames_by_pts(
    source_video: Path,
    output_dir: Path,
    *,
    profile: OCRProfile = "balanced",
    start_ms: int | None = None,
    end_ms: int | None = None,
    ffmpeg_bin: str = "ffmpeg",
    timeout_s: int = 600,
) -> list[SampledFrame]:
    """Extract sampled PNG frames using FFmpeg `fps` + `showinfo` to record exact frame PTS (ms)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    fps = PROFILE_FPS[profile]
    pattern = output_dir / "frame_%06d.png"

    cmd = [ffmpeg_bin, "-y", "-hide_banner"]
    base_offset_ms = 0
    if start_ms is not None and start_ms > 0:
        base_offset_ms = start_ms
        cmd.extend(["-ss", f"{start_ms / 1000.0:.3f}"])
    if end_ms is not None and start_ms is not None and end_ms > start_ms:
        cmd.extend(["-t", f"{(end_ms - start_ms) / 1000.0:.3f}"])
    elif end_ms is not None and start_ms is None and end_ms > 0:
        cmd.extend(["-t", f"{end_ms / 1000.0:.3f}"])

    cmd.extend(
        [
            "-i",
            str(source_video),
            "-vf",
            f"fps={fps},showinfo",
            "-fps_mode",
            "vfr",
            str(pattern),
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
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg frame sampling failed: {proc.stderr[-1000:]}")

    pts_list_ms: list[int] = []
    for line in proc.stderr.splitlines():
        if "showinfo" in line and "pts_time:" in line:
            match = _PTS_TIME_RE.search(line)
            if match:
                pts_ms = base_offset_ms + int(round(float(match.group(1)) * 1000))
                pts_list_ms.append(max(0, pts_ms))

    frame_files = sorted(output_dir.glob("frame_*.png"))
    step_ms = int(round(1000.0 / fps))
    sampled: list[SampledFrame] = []
    for idx, fpath in enumerate(frame_files):
        pts_ms = pts_list_ms[idx] if idx < len(pts_list_ms) else base_offset_ms + idx * step_ms
        sampled.append(SampledFrame(pts_ms=pts_ms, path=fpath))
    return sampled
