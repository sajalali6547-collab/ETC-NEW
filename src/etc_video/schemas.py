"""Pydantic schemas defining storyboards, config, captions, and resumable manifests."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Language = Literal["en", "hi"]
AspectRatio = Literal["9:16", "16:9"]
VisualMode = Literal["ai_video", "manim", "slide_motion"]
TransitionType = Literal["fade", "cut", "wipeleft", "wiperight"]
ClipExtensionMode = Literal["loop_crossfade", "slow_motion", "freeze_tail"]


class BrandConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = "Excellence Tuition Centre"
    short_name: str = "ETC"
    primary_color: str = "#1E3A8A"
    accent_color: str = "#F59E0B"
    background_dark: str = "#0F172A"
    background_light: str = "#1E293B"
    text_color: str = "#F8FAFC"
    watermark_enabled: bool = True


class AspectRatioSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    width: int = Field(gt=0)
    height: int = Field(gt=0)
    subtitle_margin_v: int = Field(ge=0)
    subtitle_font_size: int = Field(gt=0)


class RenderConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fps: int = Field(default=30, ge=1, le=120)
    video_codec: str = "libx264"
    audio_codec: str = "aac"
    audio_bitrate: str = "192k"
    crf: int = Field(default=22, ge=0, le=51)
    preset: str = "medium"
    clip_extension_mode: ClipExtensionMode = "loop_crossfade"
    tail_pad_s: float = Field(default=0.25, ge=0.0, le=5.0)
    transition_duration_s: float = Field(default=0.35, ge=0.0, le=3.0)
    bgm_volume: float = Field(default=0.14, ge=0.0, le=1.0)
    target_lufs: float = -16.0


class ProvidersConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script: str = "json_file"
    tts: str = "silence_stub"
    visual: str = "procedural_cpu"
    align: str = "heuristic"


class OllamaConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str = "http://127.0.0.1:11434"
    model: str = "qwen2.5:7b-instruct"
    timeout_s: int = Field(default=120, gt=0)


class ComfyUIConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str = "http://127.0.0.1:8188"
    workflow_path: str = ""
    timeout_s: int = Field(default=600, gt=0)


class PiperConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    binary: str = "piper"
    models: dict[str, str] = Field(default_factory=lambda: {"en": "", "hi": ""})


class WhisperConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_size: str = "small"
    device: str = "cpu"
    compute_type: str = "int8"


class PathsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    runs_dir: str = "runs"
    bgm_path: str = ""


class PipelineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand: BrandConfig = Field(default_factory=BrandConfig)
    render: RenderConfig = Field(default_factory=RenderConfig)
    fonts: dict[str, str] = Field(
        default_factory=lambda: {"en": "Noto Sans", "hi": "Noto Sans Devanagari"}
    )
    aspect_ratios: dict[AspectRatio, AspectRatioSpec] = Field(
        default_factory=lambda: {
            "9:16": AspectRatioSpec(
                width=1080, height=1920, subtitle_margin_v=280, subtitle_font_size=56
            ),
            "16:9": AspectRatioSpec(
                width=1920, height=1080, subtitle_margin_v=90, subtitle_font_size=46
            ),
        }
    )
    providers: ProvidersConfig = Field(default_factory=ProvidersConfig)
    ollama: OllamaConfig = Field(default_factory=OllamaConfig)
    comfyui: ComfyUIConfig = Field(default_factory=ComfyUIConfig)
    piper: PiperConfig = Field(default_factory=PiperConfig)
    whisper: WhisperConfig = Field(default_factory=WhisperConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)


class Scene(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, pattern=r"^[a-zA-Z0-9_-]+$")
    narration_text: str = Field(min_length=1)
    on_screen_text: str = ""
    formula_or_bullets: list[str] = Field(default_factory=list)
    visual_prompt: str = Field(min_length=1)
    negative_prompt: str = "blurry, distorted text, watermark, low quality"
    visual_mode: VisualMode = "ai_video"
    target_duration_s: float = Field(default=4.0, gt=0.5, le=120.0)
    transition: TransitionType = "fade"
    seed: int = Field(default=42, ge=0)
    manim_code: str = ""


class Storyboard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str = Field(min_length=1, pattern=r"^[a-zA-Z0-9_-]+$")
    title: str = Field(min_length=1)
    subject: str = "General"
    language: Language = "en"
    aspect_ratios: list[AspectRatio] = Field(default_factory=lambda: ["9:16", "16:9"])
    brand: str = "Excellence Tuition Centre"
    scenes: list[Scene] = Field(min_length=1)

    @field_validator("aspect_ratios")
    @classmethod
    def _unique_ratios(cls, ratios: list[AspectRatio]) -> list[AspectRatio]:
        if not ratios:
            raise ValueError("aspect_ratios must contain at least one format")
        seen: list[AspectRatio] = []
        for ratio in ratios:
            if ratio not in seen:
                seen.append(ratio)
        return seen


class WordTimestamp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    word: str = Field(min_length=1)
    start_s: float = Field(ge=0.0)
    end_s: float = Field(ge=0.0)


class StageRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    cache_hash: str
    artifact_path: str
    duration_s: float | None = None
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    language: Language
    stages: dict[str, StageRecord] = Field(default_factory=dict)
    outputs: dict[str, str] = Field(default_factory=dict)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> Manifest:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))
