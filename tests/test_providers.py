"""Contract tests for provider adapters (Ollama repair, ComfyUI templates, heuristic align)."""

from __future__ import annotations

import json

from etc_video.providers.align import HeuristicAlignProvider
from etc_video.providers.script import OllamaScriptProvider
from etc_video.providers.visual import _render_workflow_template
from etc_video.schemas import OllamaConfig


def test_heuristic_align_monotonic_hindi(tmp_path) -> None:
    aligner = HeuristicAlignProvider()
    words = aligner.align(
        audio_path=tmp_path / "dummy.wav",
        text="आज हम प्रकाश संश्लेषण सीखेंगे।",
        language="hi",
        duration_s=3.5,
    )
    assert len(words) == 5
    assert words[0].start_s >= 0.0
    assert words[-1].end_s <= 3.5
    for prev, curr in zip(words, words[1:], strict=False):
        assert prev.end_s <= curr.start_s + 1e-6


def test_ollama_provider_repairs_invalid_first_response(monkeypatch) -> None:
    provider = OllamaScriptProvider(OllamaConfig())
    responses = iter(
        [
            "not valid json at all",
            json.dumps(
                {
                    "title": "Newtons First Law",
                    "subject": "Physics",
                    "scenes": [
                        {
                            "id": "scene_01",
                            "narration_text": "An object at rest stays at rest.",
                            "on_screen_text": "Law of Inertia",
                            "visual_prompt": "Soccer ball resting on grass field",
                        }
                    ],
                }
            ),
        ]
    )
    monkeypatch.setattr(provider, "_call_ollama", lambda _prompt: next(responses))
    sb = provider.load_or_generate(
        topic="Newton's First Law",
        input_path=None,
        language="en",
        aspect_ratios=["9:16"],
        job_id="newton_01",
        brand="Excellence Tuition Centre",
    )
    assert sb.job_id == "newton_01"
    assert sb.aspect_ratios == ["9:16"]
    assert sb.scenes[0].on_screen_text == "Law of Inertia"


def test_comfyui_workflow_template_injection() -> None:
    template = json.dumps(
        {
            "1": {
                "inputs": {
                    "text": "{{PROMPT}}",
                    "neg": "{{NEGATIVE_PROMPT}}",
                    "width": "{{WIDTH}}",
                    "height": "{{HEIGHT}}",
                    "seed": "{{SEED}}",
                }
            }
        }
    )
    parsed = _render_workflow_template(
        template,
        prompt='Glowing "right" triangle',
        negative_prompt="blurry",
        width=1080,
        height=1920,
        seed=77,
    )
    inputs = parsed["1"]["inputs"]
    assert inputs["text"] == 'Glowing "right" triangle'
    assert inputs["width"] == 1080
    assert inputs["height"] == 1920
    assert inputs["seed"] == 77
