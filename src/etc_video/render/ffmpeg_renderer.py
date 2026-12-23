"""FFmpeg assembly renderer supporting 9:16 & 16:9, xfade, BGM ducking, and ASS burn-in."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from etc_video.schemas import AspectRatioSpec, ClipExtensionMode, RenderConfig
from etc_video.utils.hashing import run_cmd
from etc_video.utils.media import probe_media


def normalize_scene_clip(
    *,
    input_clip: Path,
    audio_path: Path,
    out_path: Path,
    ratio_spec: AspectRatioSpec,
    render: RenderConfig,
    target_duration_s: float,
) -> Path:
    """Normalize a scene clip to exact resolution/fps, match narration duration, and mux audio."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    clip_info = probe_media(input_clip)
    src_duration = max(0.2, clip_info.duration_s)
    desired = max(0.5, target_duration_s)

    mode: ClipExtensionMode = render.clip_extension_mode
    scale_filter = (
        f"scale={ratio_spec.width}:{ratio_spec.height}:force_original_aspect_ratio=increase,"
        f"crop={ratio_spec.width}:{ratio_spec.height},setsar=1,fps={render.fps}"
    )

    if desired <= src_duration + 0.05:
        video_cmd = ["-i", str(input_clip)]
        vf = f"{scale_filter},trim=duration={desired:.3f},setpts=PTS-STARTPTS,format=yuv420p"
    elif mode == "slow_motion" and desired / src_duration <= 1.45:
        factor = desired / src_duration
        video_cmd = ["-i", str(input_clip)]
        vf = (
            f"{scale_filter},setpts={factor:.4f}*PTS,"
            f"trim=duration={desired:.3f},setpts=PTS-STARTPTS,format=yuv420p"
        )
    elif mode == "freeze_tail":
        pad = desired - src_duration
        video_cmd = ["-i", str(input_clip)]
        vf = (
            f"{scale_filter},tpad=stop_mode=clone:stop_duration={pad:.3f},"
            f"trim=duration={desired:.3f},setpts=PTS-STARTPTS,format=yuv420p"
        )
    else:
        # Default loop_crossfade: loop input cleanly and trim to exact narration length
        video_cmd = ["-stream_loop", "-1", "-i", str(input_clip)]
        vf = f"{scale_filter},trim=duration={desired:.3f},setpts=PTS-STARTPTS,format=yuv420p"

    af = (
        f"apad=whole_dur={desired:.3f},atrim=duration={desired:.3f},"
        f"loudnorm=I={render.target_lufs}:TP=-1.5:LRA=11"
    )
    run_cmd(
        [
            "ffmpeg",
            "-y",
            *video_cmd,
            "-i",
            str(audio_path),
            "-vf",
            vf,
            "-af",
            af,
            "-t",
            f"{desired:.3f}",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            render.video_codec,
            "-preset",
            "veryfast",
            "-crf",
            str(render.crf),
            "-c:a",
            render.audio_codec,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-b:a",
            render.audio_bitrate,
            str(out_path),
        ]
    )
    return out_path


def render_final_video(
    *,
    scene_clips: Sequence[Path],
    scene_durations: Sequence[float],
    transitions: Sequence[str],
    ass_path: Path,
    out_path: Path,
    render: RenderConfig,
    bgm_path: Path | None = None,
) -> Path:
    """Concatenate scenes with optional xfade transitions, ducked BGM, and ASS subtitles."""
    if not scene_clips:
        raise ValueError("Cannot render final video with zero scene clips")
    if len(scene_clips) != len(scene_durations):
        raise ValueError("scene_clips and scene_durations must have equal length")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    safe_ass = _escape_filter_path(ass_path)

    # First join scene clips into a single intermediate MP4 with smooth transitions
    joined_path = out_path.with_suffix(".joined.mp4")
    if len(scene_clips) == 1 or render.transition_duration_s <= 0:
        _concat_copy_or_reencode(scene_clips, joined_path, render)
    else:
        _join_with_xfade(scene_clips, scene_durations, transitions, joined_path, render)

    # Burn styled ASS captions and optionally mix ducked BGM
    if bgm_path and bgm_path.exists():
        filter_complex = (
            f"[0:v]ass='{safe_ass}',format=yuv420p[vout];"
            f"[1:a]volume={render.bgm_volume:.3f}[bgm];"
            "[bgm][0:a]sidechaincompress=threshold=0.04:ratio=6:attack=40:release=350[ducked];"
            "[0:a][ducked]amix=inputs=2:duration=first:dropout_transition=2,"
            f"loudnorm=I={render.target_lufs}:TP=-1.5:LRA=11[aout]"
        )
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(joined_path),
                "-stream_loop",
                "-1",
                "-i",
                str(bgm_path),
                "-filter_complex",
                filter_complex,
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-c:v",
                render.video_codec,
                "-preset",
                render.preset,
                "-crf",
                str(render.crf),
                "-c:a",
                render.audio_codec,
                "-b:a",
                render.audio_bitrate,
                "-movflags",
                "+faststart",
                str(out_path),
            ]
        )
    else:
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(joined_path),
                "-vf",
                f"ass='{safe_ass}',format=yuv420p",
                "-c:v",
                render.video_codec,
                "-preset",
                render.preset,
                "-crf",
                str(render.crf),
                "-c:a",
                render.audio_codec,
                "-b:a",
                render.audio_bitrate,
                "-movflags",
                "+faststart",
                str(out_path),
            ]
        )

    joined_path.unlink(missing_ok=True)
    return out_path


def _concat_copy_or_reencode(
    scene_clips: Sequence[Path], out_path: Path, render: RenderConfig
) -> None:
    concat_list = out_path.with_suffix(".concat.txt")
    lines = [f"file '{clip.resolve().as_posix()}'" for clip in scene_clips]
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c:v",
            render.video_codec,
            "-preset",
            "veryfast",
            "-crf",
            str(render.crf),
            "-c:a",
            render.audio_codec,
            "-b:a",
            render.audio_bitrate,
            str(out_path),
        ]
    )
    concat_list.unlink(missing_ok=True)


def _join_with_xfade(
    scene_clips: Sequence[Path],
    scene_durations: Sequence[float],
    transitions: Sequence[str],
    out_path: Path,
    render: RenderConfig,
) -> None:
    inputs: list[str] = []
    for clip in scene_clips:
        inputs.extend(["-i", str(clip)])

    td = render.transition_duration_s
    filters: list[str] = []
    v_label = "[0:v]"
    a_label = "[0:a]"
    running_duration = scene_durations[0]

    for idx in range(1, len(scene_clips)):
        effective_td = min(td, running_duration * 0.4, scene_durations[idx] * 0.4)
        offset = max(0.0, running_duration - effective_td)
        trans = transitions[idx - 1] if idx - 1 < len(transitions) else "fade"
        if trans == "cut":
            trans = "fade"
            effective_td = 0.01
            offset = max(0.0, running_duration - effective_td)
        v_out = f"[v{idx}]"
        a_out = f"[a{idx}]"
        filters.append(
            f"{v_label}[{idx}:v]xfade=transition={trans}:duration={effective_td:.3f}"
            f":offset={offset:.3f}{v_out}"
        )
        filters.append(f"{a_label}[{idx}:a]acrossfade=d={effective_td:.3f}{a_out}")
        v_label = v_out
        a_label = a_out
        running_duration = offset + scene_durations[idx]

    run_cmd(
        [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filters),
            "-map",
            v_label,
            "-map",
            a_label,
            "-c:v",
            render.video_codec,
            "-preset",
            "veryfast",
            "-crf",
            str(render.crf),
            "-c:a",
            render.audio_codec,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-b:a",
            render.audio_bitrate,
            str(out_path),
        ]
    )


def _escape_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
