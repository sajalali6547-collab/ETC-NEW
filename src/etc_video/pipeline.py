"""Resumable, content-hash cached animated video pipeline runner."""

from __future__ import annotations

from pathlib import Path

from etc_video.providers.align import AlignProvider
from etc_video.providers.tts import TTSProvider
from etc_video.providers.visual import VisualProvider
from etc_video.render.ffmpeg_renderer import normalize_scene_clip, render_final_video
from etc_video.render.subtitles import write_ass_captions, write_srt
from etc_video.schemas import (
    AspectRatio,
    Manifest,
    PipelineConfig,
    StageRecord,
    Storyboard,
    WordTimestamp,
)
from etc_video.utils.hashing import stable_hash
from etc_video.utils.media import probe_media


def run_pipeline(
    *,
    storyboard: Storyboard,
    config: PipelineConfig,
    tts_provider: TTSProvider,
    visual_provider: VisualProvider,
    align_provider: AlignProvider,
    runs_dir: Path | None = None,
    force: bool = False,
) -> Manifest:
    """Execute TTS -> Alignment -> Per-scene Visuals -> Multi-aspect FFmpeg Render."""
    base_runs = runs_dir or Path(config.paths.runs_dir)
    job_dir = base_runs / storyboard.job_id
    audio_dir = job_dir / "audio"
    visual_dir = job_dir / "visuals"
    norm_dir = job_dir / "normalized"
    subs_dir = job_dir / "subs"
    out_dir = job_dir / "outputs"
    manifest_path = job_dir / "manifest.json"
    storyboard_path = job_dir / "storyboard.json"

    job_dir.mkdir(parents=True, exist_ok=True)
    storyboard_path.write_text(storyboard.model_dump_json(indent=2), encoding="utf-8")

    manifest = (
        Manifest.load(manifest_path)
        if manifest_path.exists() and not force
        else Manifest(job_id=storyboard.job_id, language=storyboard.language)
    )

    scene_audios: dict[str, Path] = {}
    scene_durations: dict[str, float] = {}
    scene_words: dict[str, list[WordTimestamp]] = {}

    # Stage 2: Voiceover TTS (shared across 9:16 and 16:9)
    for scene in storyboard.scenes:
        stage_key = f"tts:{scene.id}"
        audio_path = audio_dir / f"{scene.id}.wav"
        cache_hash = stable_hash(
            {
                "provider": tts_provider.name,
                "text": scene.narration_text,
                "lang": storyboard.language,
                "target": scene.target_duration_s,
            }
        )
        if _is_cached(manifest, stage_key, cache_hash, audio_path, force):
            duration_s = manifest.stages[stage_key].duration_s or probe_media(audio_path).duration_s
        else:
            tts_provider.synthesize(
                text=scene.narration_text,
                language=storyboard.language,
                target_duration_s=scene.target_duration_s,
                out_path=audio_path,
            )
            duration_s = probe_media(audio_path).duration_s + config.render.tail_pad_s
            manifest.stages[stage_key] = StageRecord(
                key=stage_key,
                cache_hash=cache_hash,
                artifact_path=str(audio_path),
                duration_s=round(duration_s, 3),
                metadata={"provider": tts_provider.name},
            )
            manifest.save(manifest_path)

        scene_audios[scene.id] = audio_path
        scene_durations[scene.id] = duration_s

        # Stage 4: Word-level timestamps (shared across aspect ratios)
        words = align_provider.align(
            audio_path=audio_path,
            text=scene.narration_text,
            language=storyboard.language,
            duration_s=duration_s,
        )
        scene_words[scene.id] = words

    # Build global timeline word timestamps accounting for xfade overlap
    timeline_words, _ = _build_timeline_words(
        storyboard=storyboard,
        scene_durations=scene_durations,
        scene_words=scene_words,
        transition_duration_s=config.render.transition_duration_s,
    )

    bgm_path = Path(config.paths.bgm_path) if config.paths.bgm_path else None
    font_name = config.fonts.get(storyboard.language) or config.fonts.get("en", "Noto Sans")

    # Stage 3 & 5: Generate visuals and render per requested aspect ratio
    for ratio in storyboard.aspect_ratios:
        ratio_slug = ratio.replace(":", "x")
        ratio_spec = config.aspect_ratios[ratio]
        normalized_clips: list[Path] = []
        ordered_durations: list[float] = []
        transitions: list[str] = []

        for scene in storyboard.scenes:
            duration_s = scene_durations[scene.id]
            raw_clip = visual_dir / ratio_slug / f"{scene.id}.mp4"
            vis_key = f"visual:{ratio_slug}:{scene.id}"
            vis_hash = stable_hash(
                {
                    "provider": visual_provider.name,
                    "scene": scene.model_dump(),
                    "lang": storyboard.language,
                    "width": ratio_spec.width,
                    "height": ratio_spec.height,
                    "duration_s": round(duration_s, 2),
                    "fps": config.render.fps,
                    "brand": config.brand.model_dump(),
                }
            )
            if not _is_cached(manifest, vis_key, vis_hash, raw_clip, force):
                visual_provider.generate(
                    scene=scene,
                    language=storyboard.language,
                    width=ratio_spec.width,
                    height=ratio_spec.height,
                    duration_s=duration_s,
                    fps=config.render.fps,
                    out_path=raw_clip,
                )
                manifest.stages[vis_key] = StageRecord(
                    key=vis_key,
                    cache_hash=vis_hash,
                    artifact_path=str(raw_clip),
                    duration_s=round(duration_s, 3),
                    metadata={"provider": visual_provider.name, "ratio": ratio},
                )
                manifest.save(manifest_path)

            norm_clip = norm_dir / ratio_slug / f"{scene.id}.mp4"
            norm_key = f"normalize:{ratio_slug}:{scene.id}"
            norm_hash = stable_hash(
                {
                    "vis_hash": vis_hash,
                    "audio_hash": manifest.stages[f"tts:{scene.id}"].cache_hash,
                    "render": config.render.model_dump(),
                    "ratio": ratio_spec.model_dump(),
                }
            )
            if not _is_cached(manifest, norm_key, norm_hash, norm_clip, force):
                normalize_scene_clip(
                    input_clip=raw_clip,
                    audio_path=scene_audios[scene.id],
                    out_path=norm_clip,
                    ratio_spec=ratio_spec,
                    render=config.render,
                    target_duration_s=duration_s,
                )
                manifest.stages[norm_key] = StageRecord(
                    key=norm_key,
                    cache_hash=norm_hash,
                    artifact_path=str(norm_clip),
                    duration_s=round(duration_s, 3),
                )
                manifest.save(manifest_path)

            normalized_clips.append(norm_clip)
            ordered_durations.append(duration_s)

        transitions = [scene.transition for scene in storyboard.scenes[1:]]

        srt_path = write_srt(timeline_words, subs_dir / f"{ratio_slug}.srt")
        ass_path = write_ass_captions(
            timeline_words,
            subs_dir / f"{ratio_slug}.ass",
            ratio_spec=ratio_spec,
            font_name=font_name,
            brand=config.brand,
        )

        final_mp4 = out_dir / f"{storyboard.job_id}_{ratio_slug}.mp4"
        render_final_video(
            scene_clips=normalized_clips,
            scene_durations=ordered_durations,
            transitions=transitions,
            ass_path=ass_path,
            out_path=final_mp4,
            render=config.render,
            bgm_path=bgm_path,
        )
        manifest.outputs[ratio] = str(final_mp4)
        manifest.outputs[f"{ratio}_srt"] = str(srt_path)
        manifest.save(manifest_path)

    return manifest


def _is_cached(
    manifest: Manifest, key: str, cache_hash: str, artifact_path: Path, force: bool
) -> bool:
    if force:
        return False
    rec = manifest.stages.get(key)
    return bool(rec and rec.cache_hash == cache_hash and artifact_path.exists())


def _build_timeline_words(
    *,
    storyboard: Storyboard,
    scene_durations: dict[str, float],
    scene_words: dict[str, list[WordTimestamp]],
    transition_duration_s: float,
) -> tuple[list[WordTimestamp], float]:
    """Shift per-scene word timestamps to match exact xfade timeline offsets."""
    timeline: list[WordTimestamp] = []
    running_start = 0.0
    prev_end = 0.0

    for idx, scene in enumerate(storyboard.scenes):
        duration = scene_durations[scene.id]
        if idx > 0 and transition_duration_s > 0:
            prev_duration = scene_durations[storyboard.scenes[idx - 1].id]
            eff_td = min(transition_duration_s, prev_duration * 0.4, duration * 0.4)
            if scene.transition == "cut":
                eff_td = 0.01
            running_start = max(0.0, prev_end - eff_td)
        else:
            running_start = prev_end

        for w in scene_words.get(scene.id, []):
            timeline.append(
                WordTimestamp(
                    word=w.word,
                    start_s=round(running_start + w.start_s, 3),
                    end_s=round(running_start + w.end_s, 3),
                )
            )
        prev_end = running_start + duration

    return timeline, prev_end


__all__ = ["AspectRatio", "run_pipeline"]
