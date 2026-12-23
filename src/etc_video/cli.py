"""Command-line interface for the ETC-NEW animated video pipeline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from etc_video.config import load_config
from etc_video.pipeline import run_pipeline
from etc_video.providers.registry import (
    get_align_provider,
    get_script_provider,
    get_tts_provider,
    get_visual_provider,
)
from etc_video.schemas import AspectRatio, Language


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="etc-video",
        description="Strictly local animated video pipeline for Excellence Tuition Centre.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Generate 9:16 and/or 16:9 animated lesson videos.")
    gen.add_argument("--config", type=Path, default=Path("config/default.yaml"))
    gen.add_argument("--input", type=Path, default=None, help="Path to storyboard JSON file.")
    gen.add_argument("--topic", type=str, default=None, help="Lesson topic (used with ollama).")
    gen.add_argument("--job-id", type=str, default=None, help="Override job identifier.")
    gen.add_argument("--lang", choices=["en", "hi"], default=None, help="Language: en or hi.")
    gen.add_argument(
        "--ratio",
        type=str,
        default=None,
        help="Comma-separated aspect ratios (e.g. '9:16,16:9' or '9:16').",
    )
    gen.add_argument("--script-provider", type=str, default=None)
    gen.add_argument("--tts-provider", type=str, default=None)
    gen.add_argument("--visual-provider", type=str, default=None)
    gen.add_argument("--align-provider", type=str, default=None)
    gen.add_argument("--runs-dir", type=Path, default=None)
    gen.add_argument("--bgm", type=Path, default=None, help="Optional local CC0 background music.")
    gen.add_argument("--force", action="store_true", help="Ignore cached stage outputs.")

    val = sub.add_parser("validate", help="Validate a storyboard JSON file without rendering.")
    val.add_argument("input", type=Path, help="Path to storyboard JSON file.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        from etc_video.schemas import Storyboard

        sb = Storyboard.model_validate_json(args.input.read_text(encoding="utf-8"))
        print(
            f"Valid storyboard: job_id={sb.job_id}, lang={sb.language}, "
            f"scenes={len(sb.scenes)}, ratios={sb.aspect_ratios}"
        )
        return 0

    cfg_path = args.config if args.config.exists() else None
    overrides: dict[str, Any] = {}
    if args.runs_dir is not None:
        overrides.setdefault("paths", {})["runs_dir"] = str(args.runs_dir)
    if args.bgm is not None:
        overrides.setdefault("paths", {})["bgm_path"] = str(args.bgm)

    config = load_config(cfg_path, overrides=overrides)
    script_name = args.script_provider or config.providers.script
    tts_name = args.tts_provider or config.providers.tts
    visual_name = args.visual_provider or config.providers.visual
    align_name = args.align_provider or config.providers.align

    ratios: list[AspectRatio] = []
    if args.ratio:
        for part in args.ratio.split(","):
            cleaned = part.strip()
            if cleaned not in ("9:16", "16:9"):
                parser.error(f"Unsupported aspect ratio '{cleaned}'. Use 9:16 and/or 16:9.")
            ratios.append(cleaned)  # type: ignore[arg-type]

    language: Language = args.lang or "en"
    script_provider = get_script_provider(script_name, config)
    storyboard = script_provider.load_or_generate(
        topic=args.topic,
        input_path=args.input,
        language=language,
        aspect_ratios=ratios,
        job_id=args.job_id,
        brand=config.brand.name,
    )
    if args.lang:
        storyboard = storyboard.model_copy(update={"language": args.lang})

    manifest = run_pipeline(
        storyboard=storyboard,
        config=config,
        tts_provider=get_tts_provider(tts_name, config),
        visual_provider=get_visual_provider(visual_name, config),
        align_provider=get_align_provider(align_name, config),
        runs_dir=args.runs_dir,
        force=args.force,
    )
    print(json.dumps(manifest.outputs, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
