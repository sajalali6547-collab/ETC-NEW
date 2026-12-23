"""Utility helpers for deterministic hashing and safe subprocess execution."""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any


def stable_hash(payload: Any) -> str:
    """Compute a deterministic SHA-256 hex digest for JSON-serializable data."""
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


def file_sha256(path: Path) -> str:
    """Return SHA-256 hex digest of a file's bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class CommandError(RuntimeError):
    """Raised when an external media command (ffmpeg, ffprobe, piper, manim) fails."""


def run_cmd(cmd: Sequence[str], *, cwd: Path | None = None, timeout_s: int | None = None) -> str:
    """Execute a subprocess command without a shell and return stdout."""
    proc = subprocess.run(
        list(cmd),
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise CommandError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{detail}")
    return proc.stdout
