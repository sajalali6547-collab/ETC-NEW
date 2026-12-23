"""Unit tests for Pydantic schemas, config merging, and subtitle formatting."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from etc_video.config import load_config
from etc_video.render.subtitles import write_ass_captions, write_srt
from etc_video.schemas import AspectRatioSpec, BrandConfig, Storyboard, WordTimestamp


def test_storyboard_validates_examples() -> None:
    root = Path(__file__).resolve().parent.parent
    for sample in ("pythagoras_en.json", "photosynth_hi.json"):
        sb = Storyboard.model_validate_json(
            (root / "examples" / sample).read_text(encoding="utf-8")
        )
        assert len(sb.scenes) >= 2
        assert "9:16" in sb.aspect_ratios
        assert "16:9" in sb.aspect_ratios


def test_storyboard_rejects_empty_aspect_ratios() -> None:
    with pytest.raises(ValidationError):
        Storyboard(
            job_id="bad_job",
            title="Test",
            aspect_ratios=[],
            scenes=[
                {
                    "id": "s1",
                    "narration_text": "Hello",
                    "visual_prompt": "Test visual",
                }
            ],
        )


def test_storyboard_deduplicates_aspect_ratios() -> None:
    sb = Storyboard(
        job_id="dedup_job",
        title="Test",
        aspect_ratios=["9:16", "16:9", "9:16"],
        scenes=[
            {
                "id": "s1",
                "narration_text": "Hello",
                "visual_prompt": "Test visual",
            }
        ],
    )
    assert sb.aspect_ratios == ["9:16", "16:9"]


def test_config_loads_default_yaml_with_override() -> None:
    root = Path(__file__).resolve().parent.parent
    cfg = load_config(
        root / "config" / "default.yaml",
        overrides={"render": {"fps": 24}},
    )
    assert cfg.render.fps == 24
    assert cfg.brand.name == "Excellence Tuition Centre"
    assert cfg.fonts["hi"] == "Noto Sans Devanagari"


def test_srt_and_ass_captions_handle_hindi_devanagari(tmp_path: Path) -> None:
    words = [
        WordTimestamp(word="प्रकाश", start_s=0.1, end_s=0.6),
        WordTimestamp(word="संश्लेषण", start_s=0.6, end_s=1.2),
        WordTimestamp(word="सीखें।", start_s=1.2, end_s=1.8),
    ]
    srt = write_srt(words, tmp_path / "hi.srt")
    srt_text = srt.read_text(encoding="utf-8")
    assert "00:00:00,100 --> 00:00:01,800" in srt_text
    assert "प्रकाश संश्लेषण सीखें।" in srt_text

    ass = write_ass_captions(
        words,
        tmp_path / "hi.ass",
        ratio_spec=AspectRatioSpec(
            width=1080, height=1920, subtitle_margin_v=280, subtitle_font_size=56
        ),
        font_name="Noto Sans Devanagari",
        brand=BrandConfig(),
    )
    ass_text = ass.read_text(encoding="utf-8")
    assert "PlayResX: 1080" in ass_text
    assert "PlayResY: 1920" in ass_text
    assert "Noto Sans Devanagari" in ass_text
    assert ",280,1" in ass_text
    assert "संश्लेषण" in ass_text
