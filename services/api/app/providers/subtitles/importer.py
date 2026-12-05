from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from fastapi import status

from app.core.errors import AppError

_SRT_TIME_RE = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})"
)
_VTT_SHORT_TIME_RE = re.compile(r"(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(\d{2}):(\d{2})\.(\d{3})")
_ASS_TIME_RE = re.compile(r"(\d+):(\d{2}):(\d{2})\.(\d{2})")
_ASS_OVERRIDE_RE = re.compile(r"\{[^}]*\}")


@dataclass(frozen=True)
class ImportedCue:
    start_ms: int
    end_ms: int
    text: str


def decode_subtitle_bytes(raw: bytes) -> tuple[str, str]:
    """Detect encoding among UTF-8-SIG, UTF-8, GB18030 (GBK superset), and Big5."""
    for enc in ("utf-8-sig", "utf-8", "gb18030", "big5"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise AppError(
        "VALIDATION_ERROR",
        "Could not decode subtitle file as UTF-8, GB18030/GBK, or Big5.",
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
    )


def _hms_ms(h: str, m: str, s: str, ms: str) -> int:
    return ((int(h) * 3600 + int(m) * 60 + int(s)) * 1000) + int(ms)


def parse_srt_or_vtt(text: str) -> list[ImportedCue]:
    cues: list[ImportedCue] = []
    blocks = re.split(r"\r?\n\s*\r?\n", text.strip())
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        time_line_idx: int | None = None
        start_ms = 0
        end_ms = 0
        for idx, line in enumerate(lines):
            m = _SRT_TIME_RE.search(line)
            if m:
                start_ms = _hms_ms(m.group(1), m.group(2), m.group(3), m.group(4))
                end_ms = _hms_ms(m.group(5), m.group(6), m.group(7), m.group(8))
                time_line_idx = idx
                break
            m2 = _VTT_SHORT_TIME_RE.search(line)
            if m2:
                start_ms = _hms_ms("0", m2.group(1), m2.group(2), m2.group(3))
                end_ms = _hms_ms("0", m2.group(4), m2.group(5), m2.group(6))
                time_line_idx = idx
                break
        if time_line_idx is None or end_ms <= start_ms:
            continue
        body = "\n".join(lines[time_line_idx + 1 :]).strip()
        if body:
            cues.append(ImportedCue(start_ms=start_ms, end_ms=end_ms, text=body))
    return cues


def _parse_ass_ts(raw: str) -> int | None:
    m = _ASS_TIME_RE.match(raw.strip())
    if not m:
        return None
    return (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))) * 1000 + int(
        m.group(4)
    ) * 10


def parse_ass(text: str) -> list[ImportedCue]:
    cues: list[ImportedCue] = []
    for line in text.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line[len("Dialogue:") :].split(",", 9)
        if len(parts) < 10:
            continue
        start_ms = _parse_ass_ts(parts[1])
        end_ms = _parse_ass_ts(parts[2])
        if start_ms is None or end_ms is None or end_ms <= start_ms:
            continue
        clean = _ASS_OVERRIDE_RE.sub("", parts[9]).replace("\\N", "\n").replace("\\n", "\n").strip()
        if clean:
            cues.append(ImportedCue(start_ms=start_ms, end_ms=end_ms, text=clean))
    return cues


def parse_subtitle_file(filename: str, raw: bytes) -> tuple[list[ImportedCue], str]:
    decoded, encoding = decode_subtitle_bytes(raw)
    ext = Path(filename).suffix.lower()
    if ext == ".ass" or "[Events]" in decoded:
        cues = parse_ass(decoded)
    elif ext in (".srt", ".vtt"):
        cues = parse_srt_or_vtt(decoded)
    else:
        raise AppError(
            "VALIDATION_ERROR",
            f"Unsupported subtitle extension '{ext}'. Use .srt, .ass, or .vtt.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    return cues, encoding


def extract_embedded_subtitle_to_srt(
    source_video: Path,
    stream_index: int,
    output_srt: Path,
    *,
    ffmpeg_bin: str = "ffmpeg",
    timeout_s: int = 120,
) -> Path:
    output_srt.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(source_video),
        "-map",
        f"0:{stream_index}",
        "-c:s",
        "srt",
        str(output_srt),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        check=False,
    )
    if proc.returncode != 0 or not output_srt.is_file():
        raise AppError(
            "UNSUPPORTED_MEDIA",
            f"Could not extract embedded subtitle stream {stream_index}.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return output_srt
