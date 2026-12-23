# ETC-NEW — Excellence Tuition Centre Video Pipeline

Strictly local, free, open-source (**zero paid API keys**) automated animated-video pipeline converting lesson topics or storyboards into **`9:16` Shorts/Reels** and **`16:9` YouTube lessons** in **English** and **Hindi**.

## Architecture

1. **Script / Storyboard (`json_file` | `ollama`)** — Pydantic-validated `storyboard.json`.
2. **Voiceover TTS (`silence_stub` | `piper` | `mms_hindi`)** — Shared across both aspect ratios.
3. **Word Alignment (`heuristic` | `faster_whisper`)** — Generates sidecar `.srt` and HarfBuzz/Devanagari-safe styled `.ass` captions (`Noto Sans` / `Noto Sans Devanagari`).
4. **Per-Scene Visuals (`procedural_cpu` | `comfyui_http` | `wan21_1_3b` | `manim`)** — Uses local GPU AI video (`Wan 2.1` / `ComfyUI`) when available, or 100% local CPU-friendly motion cards / Manim equations when running without a GPU.
5. **FFmpeg Multi-Aspect Assembly** — Normalizes resolution/fps, matches clip duration to voiceover, applies `xfade` transitions, optional sidechain-ducked background music, and burns styled subtitles.

## System Prerequisites

```bash
sudo apt-get update && sudo apt-get install -y ffmpeg fonts-noto-core
```

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Validate a storyboard
etc-video validate examples/pythagoras_en.json

# Run local CPU smoke render (both 9:16 and 16:9)
etc-video generate --input examples/pythagoras_en.json --ratio 9:16,16:9

# Run Hindi lesson render (Devanagari shaping via libass + Noto Sans Devanagari)
etc-video generate --input examples/photosynth_hi.json --lang hi --ratio 9:16,16:9
```

Outputs are saved under `runs/<job_id>/outputs/` along with `manifest.json` for content-hash resumable caching.

## Local Piper Voice Setup (English & Hindi, Zero Paid Keys)

```bash
pip install -e ".[tts]"
python scripts/setup_piper.py --piper-binary .venv/bin/piper
```

This downloads open-source ONNX voices (`en_US-lessac-medium` and `hi_IN-priyamvada-medium`) into `assets/voices/` (gitignored) and writes `config/local.yaml` with `providers.tts: piper`.

Generate your first real voiced Class 10 Ohm's Law lessons (both `9:16` and `16:9`):

```bash
etc-video generate --config config/local.yaml --input examples/ohms_law_en.json
etc-video generate --config config/local.yaml --input examples/ohms_law_hi.json --lang hi
```

Alternate Hindi voices supported by `scripts/setup_piper.py`: `hi_IN-pratham-medium`, `hi_IN-rohan-medium`. Alternate English voice: `en_US-amy-medium`.

## Optional Local Extras (Zero Paid Keys)

| Extra | Command | Purpose |
| :--- | :--- | :--- |
| Local Piper TTS (EN/HI) | `pip install -e ".[tts]"` | Fast CPU ONNX narration (configure via `scripts/setup_piper.py`) |
| Local Whisper Captions | `pip install -e ".[whisper]"` | `faster-whisper` word-level timestamps |
| Local GPU Video (Wan 2.1) | `pip install -e ".[gpu]"` | `Wan2.1-T2V-1.3B` via `diffusers` (requires CUDA GPU) |
| Local Manim Equations | `pip install -e ".[manim]"` | Exact math/physics formula animations |

Using a local **ComfyUI** server (`Wan 2.1`, `LTX-Video`, `AnimateDiff`):

```bash
etc-video generate --input examples/pythagoras_en.json --visual-provider comfyui_http
```

## Testing & Linting

```bash
pytest
ruff check src tests
```
