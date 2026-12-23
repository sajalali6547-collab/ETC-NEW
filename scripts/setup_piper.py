#!/usr/bin/env python3
"""Download open-source local Piper ONNX voices (English & Hindi) with zero paid APIs.

Usage:
    python scripts/setup_piper.py
    python scripts/setup_piper.py --hi-voice hi_IN-rohan-medium --en-voice en_US-amy-medium
"""

from __future__ import annotations

import argparse
import shutil
import sys
import urllib.request
from pathlib import Path

BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main"

# Curated open-source voices verified in rhasspy/piper-voices
VOICES: dict[str, tuple[str, str]] = {
    # English
    "en_US-lessac-medium": ("en", "en/en_US/lessac/medium/en_US-lessac-medium"),
    "en_US-amy-medium": ("en", "en/en_US/amy/medium/en_US-amy-medium"),
    # Hindi (Devanagari)
    "hi_IN-priyamvada-medium": ("hi", "hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium"),
    "hi_IN-pratham-medium": ("hi", "hi/hi_IN/pratham/medium/hi_IN-pratham-medium"),
    "hi_IN-rohan-medium": ("hi", "hi/hi_IN/rohan/medium/hi_IN-rohan-medium"),
}


def download_file(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        print(f"[skip] already exists: {dest}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"[download] {url} -> {dest}")
    try:
        with urllib.request.urlopen(url, timeout=180) as resp, tmp.open("wb") as out:
            shutil.copyfileobj(resp, out)
        tmp.replace(dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def download_voice(voice_name: str, voices_dir: Path) -> Path:
    _, rel_prefix = VOICES[voice_name]
    onnx_path = voices_dir / f"{voice_name}.onnx"
    json_path = voices_dir / f"{voice_name}.onnx.json"
    download_file(f"{BASE_URL}/{rel_prefix}.onnx", onnx_path)
    download_file(f"{BASE_URL}/{rel_prefix}.onnx.json", json_path)
    if onnx_path.stat().st_size < 1_000_000:
        raise RuntimeError(f"Downloaded ONNX file looks too small/corrupt: {onnx_path}")
    return onnx_path


def write_local_config(
    *,
    base_config: Path,
    local_config: Path,
    en_model: Path,
    hi_model: Path,
    piper_binary: str,
) -> None:
    import yaml

    data = yaml.safe_load(base_config.read_text(encoding="utf-8"))
    data.setdefault("providers", {})["tts"] = "piper"
    data.setdefault("piper", {})["binary"] = piper_binary
    data["piper"]["models"] = {
        "en": str(en_model),
        "hi": str(hi_model),
    }
    local_config.parent.mkdir(parents=True, exist_ok=True)
    rendered_yaml = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    local_config.write_text(rendered_yaml, encoding="utf-8")
    print(f"[config] wrote {local_config}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download local Piper EN/HI ONNX voice models.")
    parser.add_argument(
        "--en-voice",
        default="en_US-lessac-medium",
        choices=[k for k, (lang, _) in VOICES.items() if lang == "en"],
    )
    parser.add_argument(
        "--hi-voice",
        default="hi_IN-priyamvada-medium",
        choices=[k for k, (lang, _) in VOICES.items() if lang == "hi"],
    )
    parser.add_argument("--voices-dir", type=Path, default=Path("assets/voices"))
    parser.add_argument("--base-config", type=Path, default=Path("config/default.yaml"))
    parser.add_argument("--write-config", type=Path, default=Path("config/local.yaml"))
    parser.add_argument("--piper-binary", default="piper")
    args = parser.parse_args(argv)

    en_model = download_voice(args.en_voice, args.voices_dir)
    hi_model = download_voice(args.hi_voice, args.voices_dir)

    if args.base_config.exists() and args.write_config:
        write_local_config(
            base_config=args.base_config,
            local_config=args.write_config,
            en_model=en_model,
            hi_model=hi_model,
            piper_binary=args.piper_binary,
        )

    print(
        "\nReady! Run:\n"
        f"  etc-video generate --config {args.write_config} "
        "--input examples/ohms_law_en.json\n"
        f"  etc-video generate --config {args.write_config} "
        "--input examples/ohms_law_hi.json --lang hi"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
