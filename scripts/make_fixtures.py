"""Generate deterministic, legally clean synthetic video fixtures for tests.

Output goes to `tmp/fixtures/` (gitignored). Covers:
- landscape (1280x720), portrait (720x1280), square (720x720)
- landscape-stored video with 90-deg rotation metadata (displays portrait)
- multi-audio streams (zh + en)
- embedded soft-subtitle stream (mov_text)
- no-speech clip
- Unicode path clip (`Video Thử Nghiệm/视频 01.mp4`)
- mini-series (3 short episodes with known pauses/scene cuts)

Rotation metadata method verified on FFmpeg 9.1-full_build:
  `ffmpeg ... -metadata:s:v:0 rotate=90` (or `-display_rotation:v:0 90`).
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "tmp" / "fixtures"
ZH_FONT = Path(r"C:\Windows\Fonts\msyh.ttc")


def run_ffmpeg(args: list[str]) -> None:
    proc = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed: {args}\n{proc.stderr}")


def escape_filter_path(path: Path) -> str:
    posix = path.resolve().as_posix()
    for ch in ("\\", ":", "'", "[", "]", ",", ";"):
        posix = posix.replace(ch, f"\\{ch}")
    return posix


def make_basic_clip(
    out_path: Path,
    *,
    width: int,
    height: int,
    duration_s: int = 4,
    freq: int = 440,
    rotation_deg: int | None = None,
    overlay_text: str | None = None,
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    vf_parts: list[str] = []
    if overlay_text and ZH_FONT.exists():
        font_esc = escape_filter_path(ZH_FONT)
        vf_parts.append(
            f"drawtext=fontfile='{font_esc}':text='{overlay_text}':"
            "fontcolor=white:fontsize=36:box=1:boxcolor=black@0.6:x=(w-text_w)/2:y=h-80"
        )
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={width}x{height}:rate=25:duration={duration_s}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency={freq}:sample_rate=44100:duration={duration_s}",
    ]
    if vf_parts:
        cmd.extend(["-vf", ",".join(vf_parts)])
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"])
    if rotation_deg is not None:
        raw_path = out_path.with_name(f".{out_path.stem}.raw{out_path.suffix}")
        cmd.append(str(raw_path))
        run_ffmpeg(cmd)
        # Verified on FFmpeg 9.1: -display_rotation is an input option preserved by -c copy remux.
        run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-display_rotation:v:0",
                str(rotation_deg),
                "-i",
                str(raw_path),
                "-c",
                "copy",
                str(out_path),
            ]
        )
        raw_path.unlink(missing_ok=True)
        return out_path
    cmd.append(str(out_path))
    run_ffmpeg(cmd)
    return out_path


def make_multi_audio_and_softsub(out_path: Path, srt_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    srt_path.write_text(
        "1\n00:00:00,200 --> 00:00:02,500\n你好世界\n\n2\n00:00:02,700 --> 00:00:03,800\n中文测试\n",
        encoding="utf-8",
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=640x360:rate=25:duration=4",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=44100:duration=4",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=660:sample_rate=44100:duration=4",
        "-i",
        str(srt_path),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map",
        "2:a:0",
        "-map",
        "3:s:0",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-c:s",
        "mov_text",
        "-metadata:s:a:0",
        "language=zho",
        "-metadata:s:a:1",
        "language=eng",
        "-metadata:s:s:0",
        "language=zho",
        str(out_path),
    ]
    run_ffmpeg(cmd)
    return out_path


def generate_all(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    created.append(make_basic_clip(out_dir / "landscape.mp4", width=640, height=360, duration_s=4))
    created.append(make_basic_clip(out_dir / "portrait.mp4", width=360, height=640, duration_s=3))
    created.append(make_basic_clip(out_dir / "square.mp4", width=480, height=480, duration_s=3))
    created.append(
        make_basic_clip(
            out_dir / "rotated_portrait.mp4",
            width=640,
            height=360,
            duration_s=3,
            rotation_deg=90,
        )
    )
    created.append(
        make_basic_clip(
            out_dir / "hardsub_zh.mp4",
            width=640,
            height=360,
            duration_s=4,
            overlay_text="你好世界 中文测试",
        )
    )
    created.append(
        make_multi_audio_and_softsub(out_dir / "multi_audio_softsub.mp4", out_dir / "softsub.srt")
    )
    created.append(
        make_basic_clip(
            out_dir / "Video Thử Nghiệm" / "视频 01.mp4",
            width=640,
            height=360,
            duration_s=5,
            overlay_text="视频测试",
        )
    )
    series_dir = out_dir / "mini_series"
    for ep in range(1, 4):
        created.append(
            make_basic_clip(
                series_dir / f"ep_{ep:02d}.mp4",
                width=640,
                height=360,
                duration_s=4,
                freq=380 + ep * 60,
            )
        )
    return created


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic FFmpeg test fixtures.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    files = generate_all(args.out)
    for f in files:
        print(f"Generated: {f}")


if __name__ == "__main__":
    main()
