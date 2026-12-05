from __future__ import annotations

from pathlib import Path


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a filesystem path for FFmpeg filter option values (ass/subtitles/fontsdir).

    Always use forward slashes to avoid Windows backslash ambiguity, then escape
    characters that are special to libavfilter option parsing.
    """
    posix = path.resolve().as_posix()
    for ch in ("\\", ":", "'", "[", "]", ",", ";"):
        posix = posix.replace(ch, f"\\{ch}")
    return posix
