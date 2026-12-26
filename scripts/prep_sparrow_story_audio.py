#!/usr/bin/env python3
"""Prepare Piper Hindi narration, exact timeline JSON, ASS subtitles, and lullaby -14 LUFS mix."""

from __future__ import annotations

import json
import math
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SR = 48000
LINE_PAUSE_S = 0.55
CHAPTER_PAUSE_S = 1.05


def run_cmd(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")


def ffprobe_duration(path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    return float(proc.stdout.strip())


def fast_moving_avg(x: np.ndarray, window: int) -> np.ndarray:
    """O(N) centered moving average using cumulative sum (avoids slow O(N*M) convolve)."""
    w = max(1, int(window))
    pad_l = w // 2
    pad_r = w - 1 - pad_l
    xp = np.pad(x.astype(np.float64, copy=False), (pad_l, pad_r), mode="constant")
    cs = np.concatenate(([0.0], np.cumsum(xp)))
    return ((cs[w:] - cs[:-w]) / float(w)).astype(np.float32)


def synth_lullaby_and_ambience(
    chapters_meta: list[dict],
    total_dur: float,
    out_wav: Path,
) -> None:
    """Synthesize warm music-box / felt-piano lullaby + river/rain/crickets foley bed."""
    n = int(math.ceil(total_dur * SR))
    t = np.arange(n, dtype=np.float32) / SR
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)

    # Gentle C-major / A-minor pentatonic music-box lullaby arpeggio (no drums!)
    prog = [
        [261.63, 329.63, 392.00, 523.25],  # C
        [220.00, 261.63, 329.63, 440.00],  # Am
        [174.61, 220.00, 261.63, 349.23],  # F
        [196.00, 246.94, 293.66, 392.00],  # G
    ]
    bar_s = 4.0
    note_s = 1.0
    num_bars = int(math.ceil(total_dur / bar_s))
    rng = np.random.default_rng(42)

    for b in range(num_bars):
        chord = prog[b % len(prog)]
        b_start = b * bar_s
        # Warm soft sustained pad per bar
        i0 = int(b_start * SR)
        i1 = min(n, int((b_start + bar_s) * SR))
        if i1 <= i0:
            break
        lt = t[i0:i1] - b_start
        env = np.maximum(0.0, np.sin(np.pi * lt / bar_s)) ** 0.8
        pad = sum(np.sin(2.0 * np.pi * (f * 0.5) * lt) * 0.045 for f in chord[:3]) * env
        left[i0:i1] += pad
        right[i0:i1] += pad

        # Delicate music-box bell plucks (sparse & soothing)
        order = [0, 2, 1, 3]
        for k, note_idx in enumerate(order):
            ns = b_start + k * note_s + float(rng.uniform(-0.02, 0.02))
            j0 = max(0, int(ns * SR))
            j1 = min(n, int((ns + 2.2) * SR))
            if j1 <= j0:
                continue
            nt = t[j0:j1] - ns
            freq = chord[note_idx] * (2.0 if note_idx == 3 else 1.0)
            bell = (
                np.sin(2.0 * np.pi * freq * nt) * np.exp(-nt * 2.8) * 0.095
                + np.sin(2.0 * np.pi * freq * 2.0 * nt) * np.exp(-nt * 5.2) * 0.022
            )
            pan = 0.35 + 0.3 * (k / 3.0)
            left[j0:j1] += bell * (1.0 - pan)
            right[j0:j1] += bell * pan

    # Soft scene-aware foley beds (river shimmer, gentle rain during storm, crickets at night)
    white = rng.standard_normal(n).astype(np.float32)
    soft_noise = fast_moving_avg(white, 48)
    river = soft_noise * 0.16

    rain_env = np.zeros(n, dtype=np.float32)
    cricket_env = np.zeros(n, dtype=np.float32)
    for cm in chapters_meta:
        i0 = max(0, int(cm["start_s"] * SR))
        i1 = min(n, int(cm["end_s"] * SR))
        sc = cm["scene"]
        if sc in ("clouds", "rising", "idea", "rescue"):
            rain_env[i0:i1] = 0.30 if sc != "clouds" else 0.15
        if sc in ("village", "friends", "lanterns", "goodnight"):
            cricket_env[i0:i1] = 0.022

    # Smooth transitions on foley envelopes (~0.5s fade window)
    rain_env = fast_moving_avg(rain_env, 24000)
    cricket_env = fast_moving_avg(cricket_env, 24000)

    # Gentle rain noise (brighter than river)
    rain_sig = fast_moving_avg(white, 14) * rain_env

    # Distant soft cricket chirp pulse (~4.1 kHz, very subtle)
    chirp_gate = (np.sin(2.0 * np.pi * 0.45 * t) > 0.72).astype(np.float32)
    chirp_mod = (np.sin(2.0 * np.pi * 16.0 * t) > 0.0).astype(np.float32)
    crickets = np.sin(2.0 * np.pi * 4120.0 * t) * chirp_gate * chirp_mod * cricket_env

    left = left + river + rain_sig + crickets * 0.7
    right = right + np.roll(river, 320) + np.roll(rain_sig, 210) + crickets * 0.9

    # Fade in / out overall bed
    fi = min(n, int(2.0 * SR))
    fo = min(n, int(3.5 * SR))
    left[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    right[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    left[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
    right[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)

    stereo = np.nan_to_num(np.stack([left, right], axis=1), nan=0.0, posinf=0.95, neginf=-0.95)
    stereo = np.clip(stereo, -0.95, 0.95)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((stereo * 32767).astype(np.int16).tobytes())


def fmt_ass(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def esc_ass(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def write_ass(
    story_title: str,
    story_sub: str,
    chapters_meta: list[dict],
    lines_meta: list[dict],
    total_dur: float,
    out_path: Path,
) -> None:
    """Quiet warm paper-lantern Hindi subtitles on the bottom dark band + opening title strip."""
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1920\n"
        "PlayResY: 1080\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Title,Noto Sans Devanagari,88,&H00E8F4FF,&H00FFFFFF,&H00120E0A,&H99000000,"
        "-1,0,0,0,100,100,0,0,1,3,3,5,120,120,0,1\n"
        "Style: Sub,Noto Sans Devanagari,42,&H00B7E4FD,&H00FFFFFF,&H00120E0A,&H99000000,"
        "0,0,0,0,100,100,0,0,1,2,2,2,140,140,56,1\n"
        "Style: Cap,Noto Sans Devanagari,44,&H00EAF3FA,&H00FFFFFF,&H00090E1A,&H88000000,"
        "0,0,0,0,100,100,0,0,1,3,2,2,140,140,48,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    ev: list[str] = [
        # Soft opening title over the glowing moonlit scene (0s - 4.6s)
        f"Dialogue: 1,0:00:00.40,0:00:04.80,Title,,0,0,0,,"
        f"{{\\pos(960,415)\\fad(600,700)}}{esc_ass(story_title)}",
        f"Dialogue: 1,0:00:00.90,0:00:04.80,Sub,,0,0,0,,"
        f"{{\\pos(960,520)\\fad(600,700)}}{esc_ass(story_sub)}",
    ]

    # Chapter corner ribbon (subtle amber whisper top-left)
    for cm in chapters_meta:
        s0 = fmt_ass(cm["start_s"] + 0.3)
        s1 = fmt_ass(min(cm["end_s"], cm["start_s"] + 4.2))
        ev.append(
            f"Dialogue: 1,{s0},{s1},Sub,,0,0,0,,"
            f"{{\\an7\\pos(68,46)\\fs32\\b1\\c&H006ED2FB&\\fad(500,600)}}{esc_ass(cm['title'])}"
        )

    # Spoken narration subtitles
    for lm in lines_meta:
        ev.append(
            f"Dialogue: 0,{fmt_ass(lm['start_s'])},{fmt_ass(lm['end_s'] + 0.25)},Cap,,0,0,0,,"
            f"{{\\fad(160,180)}}{esc_ass(lm['text'])}"
        )

    # Final gentle goodnight card at end
    g0 = max(0.0, total_dur - 4.5)
    ev.append(
        f"Dialogue: 1,{fmt_ass(g0)},{fmt_ass(total_dur)},Title,,0,0,0,,"
        r"{\pos(960,460)\fs92\c&H009CE4FF&\fad(700,900)}शुभ रात्रि"
    )
    out_path.write_text(header + "\n".join(ev) + "\n", encoding="utf-8")


def master_audio(voice_wav: Path, bgm_wav: Path, out_wav: Path, dur: float) -> dict:
    pre = out_wav.with_suffix(".pre.wav")
    fc = (
        f"[1:a]atrim=0:{dur:.3f},volume=0.85[bgm];"
        "[0:a]asplit=2[vs][vm];"
        "[bgm][vs]sidechaincompress=threshold=0.025:ratio=6:attack=45:release=500[dk];"
        "[vm][dk]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[mix]"
    )
    run_cmd(
        [
            "ffmpeg", "-y", "-i", str(voice_wav), "-i", str(bgm_wav),
            "-filter_complex", fc, "-map", "[mix]", "-t", f"{dur:.3f}",
            "-ar", str(SR), "-ac", "2", str(pre),
        ]
    )
    p1 = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(pre), "-af",
         "loudnorm=I=-14:TP=-1.0:LRA=8:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    stats = json.loads(re.search(r"\{\s*\"input_i\".*?\}", p1.stderr, re.S).group(0))
    ln = (
        f"loudnorm=I=-14:TP=-1.0:LRA=8:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true"
    )
    run_cmd(["ffmpeg", "-y", "-i", str(pre), "-af", ln, "-ar", str(SR), "-ac", "2", str(out_wav)])
    pre.unlink(missing_ok=True)
    pv = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(out_wav), "-af",
         "loudnorm=I=-14:TP=-1.0:LRA=8:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    return json.loads(re.search(r"\{\s*\"input_i\".*?\}", pv.stderr, re.S).group(0))


def main() -> int:
    story_path = Path("examples/sparrow_bedtime_story_hi.json")
    work = Path("runs/sparrow_story_hi")
    audio_dir = work / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    piper_bin = Path(".venv/bin/piper")
    hi_model = Path("assets/voices/hi_IN-priyamvada-medium.onnx")
    story = json.loads(story_path.read_text(encoding="utf-8"))

    print("[1/4] Synthesizing 50 Hindi story lines with Piper TTS...")
    cursor = 2.6  # gentle moonlit opening before narration starts
    concat_parts: list[Path | float] = [cursor]
    chapters_meta: list[dict] = []
    lines_meta: list[dict] = []

    for ci, ch in enumerate(story["chapters"]):
        ch_start = 0.0 if ci == 0 else cursor
        for li, text in enumerate(ch["lines"]):
            tag = f"{ch['id']}_l{li+1:02d}"
            raw_w = audio_dir / f"{tag}_raw.wav"
            std_w = audio_dir / f"{tag}.wav"
            if not std_w.exists():
                proc = subprocess.run(
                    [
                        str(piper_bin), "--model", str(hi_model),
                        "--length_scale", "1.12",  # calmer bedtime pacing!
                        "--sentence_silence", "0.35",
                        "--output_file", str(raw_w),
                    ],
                    input=text, text=True, capture_output=True, check=False,
                )
                if proc.returncode != 0:
                    raise RuntimeError(f"Piper failed on {tag}: {proc.stderr}")
                run_cmd(
                    ["ffmpeg", "-y", "-i", str(raw_w), "-ar", str(SR), "-ac", "1", str(std_w)]
                )
                raw_w.unlink(missing_ok=True)
            dur = ffprobe_duration(std_w)
            lines_meta.append(
                {
                    "id": tag,
                    "chapter": ch["id"],
                    "text": text,
                    "start_s": round(cursor, 3),
                    "end_s": round(cursor + dur, 3),
                }
            )
            concat_parts.append(std_w)
            pause = CHAPTER_PAUSE_S if li == len(ch["lines"]) - 1 else LINE_PAUSE_S
            if ci == len(story["chapters"]) - 1 and li == len(ch["lines"]) - 1:
                pause = 4.2  # cozy lingering lullaby ending
            concat_parts.append(pause)
            cursor += dur + pause
        chapters_meta.append(
            {
                "id": ch["id"],
                "scene": ch["scene"],
                "title": ch["title"],
                "start_s": round(ch_start, 3),
                "end_s": round(cursor, 3),
            }
        )
        print(f"      [{ch['id']}] {ch['scene']:10s} {ch_start:6.1f}s -> {cursor:6.1f}s")

    total_dur = round(cursor, 3)
    print(f"      TOTAL DURATION: {total_dur:.2f}s ({total_dur/60:.2f} min)")

    # Concatenate voice track with exact pauses via Python numpy (fast & deterministic!)
    voice_full = audio_dir / "voice_full.wav"
    chunks: list[np.ndarray] = []
    for item in concat_parts:
        if isinstance(item, float):
            chunks.append(np.zeros(int(round(item * SR)), dtype=np.int16))
        else:
            with wave.open(str(item), "rb") as wf:
                chunks.append(np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16))
    full_pcm = np.concatenate(chunks)
    with wave.open(str(voice_full), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(full_pcm.tobytes())

    actual_dur = ffprobe_duration(voice_full)
    chapters_meta[-1]["end_s"] = round(actual_dur, 3)

    print("[2/4] Synthesizing lullaby music-box + river/rain/cricket ambience...")
    bgm_wav = audio_dir / "lullaby_bed.wav"
    synth_lullaby_and_ambience(chapters_meta, actual_dur, bgm_wav)

    print("[3/4] Mastering voice + ducked lullaby to -14 LUFS (two-pass EBU R128)...")
    master_wav = audio_dir / "master_14lufs.wav"
    stats = master_audio(voice_full, bgm_wav, master_wav, actual_dur)
    print(f"      Verified loudness: I={stats.get('input_i')} LUFS, TP={stats.get('input_tp')} dBTP")

    print("[4/4] Writing timeline.json & story_hi.ass...")
    timeline = {
        "title": story["title"],
        "subtitle": story["subtitle"],
        "duration": round(actual_dur, 3),
        "chapters": chapters_meta,
        "lines": lines_meta,
    }
    (work / "timeline.json").write_text(
        json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_ass(
        story["title"], story["subtitle"], chapters_meta, lines_meta, actual_dur, work / "story_hi.ass"
    )
    print("AUDIO + TIMELINE READY!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
