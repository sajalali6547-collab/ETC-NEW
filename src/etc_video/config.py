"""YAML config loading helper."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from etc_video.schemas import PipelineConfig


def load_config(
    path: Path | None = None, overrides: dict[str, Any] | None = None
) -> PipelineConfig:
    """Load PipelineConfig from YAML (or defaults) and apply shallow/nested overrides."""
    data: dict[str, Any] = {}
    if path is not None:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if raw is not None:
            if not isinstance(raw, dict):
                raise ValueError(f"Config file {path} must contain a YAML mapping")
            data = raw
    if overrides:
        data = _deep_merge(data, overrides)
    return PipelineConfig.model_validate(data)


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        elif value is not None:
            merged[key] = value
    return merged
