"""Media inspection helpers backed by ffprobe."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from etc_video.utils.hashing import run_cmd


@dataclass(frozen=True)
class MediaInfo:
    duration_s: float
    width: int | None
    height: int | None
    has_audio: bool
    has_video: bool


def probe_media(path: Path) -> MediaInfo:
    """Inspect duration, dimensions, and stream presence using ffprobe."""
    if not path.exists():
        raise FileNotFoundError(f"Media file does not exist: {path}")
    raw = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    data = json.loads(raw)
    streams = data.get("streams", [])
    fmt = data.get("format", {})

    duration = float(fmt.get("duration", 0.0) or 0.0)
    width: int | None = None
    height: int | None = None
    has_audio = False
    has_video = False

    for stream in streams:
        codec_type = stream.get("codec_type")
        if codec_type == "video" and not has_video:
            has_video = True
            width = int(stream.get("width", 0)) or None
            height = int(stream.get("height", 0)) or None
        elif codec_type == "audio":
            has_audio = True
        if duration == 0.0 and stream.get("duration"):
            duration = float(stream["duration"])

    return MediaInfo(
        duration_s=duration,
        width=width,
        height=height,
        has_audio=has_audio,
        has_video=has_video,
    )
