"""Factory registry resolving provider names from config/CLI flags."""

from __future__ import annotations

from etc_video.providers.align import (
    AlignProvider,
    FasterWhisperAlignProvider,
    HeuristicAlignProvider,
)
from etc_video.providers.script import (
    JsonFileScriptProvider,
    OllamaScriptProvider,
    ScriptProvider,
)
from etc_video.providers.tts import (
    MMSHindiTTSProvider,
    PiperTTSProvider,
    SilenceStubTTSProvider,
    TTSProvider,
)
from etc_video.providers.visual import (
    ComfyUIVisualProvider,
    DiffusersWanVisualProvider,
    ManimVisualProvider,
    ProceduralCPUVisualProvider,
    VisualProvider,
)
from etc_video.schemas import PipelineConfig


def get_script_provider(name: str, config: PipelineConfig) -> ScriptProvider:
    if name == "json_file":
        return JsonFileScriptProvider()
    if name == "ollama":
        return OllamaScriptProvider(config.ollama)
    raise ValueError(f"Unknown script provider '{name}'. Available: json_file, ollama")


def get_tts_provider(name: str, config: PipelineConfig) -> TTSProvider:
    if name == "silence_stub":
        return SilenceStubTTSProvider()
    if name == "piper":
        return PiperTTSProvider(config.piper)
    if name == "mms_hindi":
        return MMSHindiTTSProvider()
    raise ValueError(f"Unknown tts provider '{name}'. Available: silence_stub, piper, mms_hindi")


def get_visual_provider(name: str, config: PipelineConfig) -> VisualProvider:
    if name == "procedural_cpu":
        return ProceduralCPUVisualProvider(config.brand, config.fonts)
    if name == "comfyui_http":
        return ComfyUIVisualProvider(config.comfyui)
    if name == "wan21_1_3b":
        return DiffusersWanVisualProvider()
    if name == "manim":
        return ManimVisualProvider()
    raise ValueError(
        f"Unknown visual provider '{name}'. "
        "Available: procedural_cpu, comfyui_http, wan21_1_3b, manim"
    )


def get_align_provider(name: str, config: PipelineConfig) -> AlignProvider:
    if name == "heuristic":
        return HeuristicAlignProvider()
    if name == "faster_whisper":
        return FasterWhisperAlignProvider(config.whisper)
    raise ValueError(f"Unknown align provider '{name}'. Available: heuristic, faster_whisper")
