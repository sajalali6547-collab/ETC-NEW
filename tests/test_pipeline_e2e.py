"""End-to-end FFmpeg smoke test covering 9:16 + 16:9, Hindi Devanagari, and resumable caching."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from etc_video.pipeline import run_pipeline
from etc_video.providers.align import HeuristicAlignProvider
from etc_video.providers.tts import SilenceStubTTSProvider
from etc_video.providers.visual import ProceduralCPUVisualProvider
from etc_video.schemas import AspectRatioSpec, PipelineConfig, RenderConfig, Scene, Storyboard
from etc_video.utils.media import probe_media

requires_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe required for end-to-end render test",
)


@requires_ffmpeg
def test_pipeline_renders_both_ratios_and_caches(tmp_path: Path) -> None:
    cfg = PipelineConfig(
        render=RenderConfig(fps=15, preset="ultrafast", transition_duration_s=0.25),
        aspect_ratios={
            "9:16": AspectRatioSpec(
                width=360, height=640, subtitle_margin_v=90, subtitle_font_size=22
            ),
            "16:9": AspectRatioSpec(
                width=640, height=360, subtitle_margin_v=36, subtitle_font_size=20
            ),
        },
    )
    sb = Storyboard(
        job_id="smoke_hi",
        title="प्रकाश संश्लेषण",
        subject="Science",
        language="hi",
        aspect_ratios=["9:16", "16:9"],
        scenes=[
            Scene(
                id="s1",
                narration_text="एक्सीलेंस ट्यूशन सेंटर में स्वागत है।",
                on_screen_text="प्रकाश संश्लेषण",
                formula_or_bullets=["CO₂ + H₂O → ग्लूकोज़"],
                visual_prompt="Sunlit green leaf",
                target_duration_s=1.4,
                transition="fade",
                seed=1,
            ),
            Scene(
                id="s2",
                narration_text="पौधे सूर्य से ऊर्जा लेते हैं।",
                on_screen_text="मुख्य नियम",
                formula_or_bullets=["सूर्य का प्रकाश आवश्यक है"],
                visual_prompt="Sunlight hitting leaf",
                target_duration_s=1.4,
                transition="wipeleft",
                seed=2,
            ),
        ],
    )

    tts = SilenceStubTTSProvider()
    visual = ProceduralCPUVisualProvider(cfg.brand, cfg.fonts)
    align = HeuristicAlignProvider()

    manifest = run_pipeline(
        storyboard=sb,
        config=cfg,
        tts_provider=tts,
        visual_provider=visual,
        align_provider=align,
        runs_dir=tmp_path,
    )

    out_v = Path(manifest.outputs["9:16"])
    out_h = Path(manifest.outputs["16:9"])
    assert out_v.exists() and out_h.exists()

    info_v = probe_media(out_v)
    info_h = probe_media(out_h)
    assert info_v.has_video and info_v.has_audio
    assert (info_v.width, info_v.height) == (360, 640)
    assert info_v.duration_s > 2.0

    assert info_h.has_video and info_h.has_audio
    assert (info_h.width, info_h.height) == (640, 360)
    assert info_h.duration_s > 2.0

    # Verify resumable cache hits: visual clip mtime stays unchanged on second run
    cached_clip = tmp_path / "smoke_hi" / "visuals" / "9x16" / "s1.mp4"
    mtime_before = cached_clip.stat().st_mtime_ns
    run_pipeline(
        storyboard=sb,
        config=cfg,
        tts_provider=tts,
        visual_provider=visual,
        align_provider=align,
        runs_dir=tmp_path,
    )
    assert cached_clip.stat().st_mtime_ns == mtime_before
