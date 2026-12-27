#!/usr/bin/env python3
"""Prepare 4-voice Piper Hindi narration, eerie horror soundtrack, timeline.json & ASS subtitles
for 'Aadhi Raat Ka Station (आधी रात का स्टेशन)' — 100% local & free!"""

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

# Voice differentiation via pitch-preserving/formant-shifting FFmpeg filters on local Piper Hindi TTS
VOICE_FX = {
    "narrator": (
        "asetrate=22050*0.86,aresample=48000,atempo=1.08,"
        "equalizer=f=180:width_type=o:width=1.2:g=4.5,"
        "highpass=f=65,lowpass=f=7200"
    ),
    "aarav": (
        "asetrate=22050*0.95,aresample=48000,atempo=1.09,"
        "equalizer=f=320:width_type=o:width=1.0:g=2.0"
    ),
    "meera": (
        "asetrate=22050*1.04,aresample=48000,atempo=1.02"
    ),
    "stationmaster": (
        "asetrate=22050*0.76,aresample=48000,atempo=1.10,"
        "equalizer=f=140:width_type=o:width=1.2:g=6.0,"
        "aecho=0.8:0.82:85|170:0.35|0.20,lowpass=f=5400"
    ),
}


def run_cmd(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")


def ffprobe_duration(path: Path) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(proc.stdout.strip())


def clean_tts_text(text: str) -> str:
    # Strip inline Gemini-TTS tags like <short pause>, <chuckle>, <gasp>, <sigh>
    t = re.sub(r"<short pause>", " ... ", text)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"(\.\.\.\s*){2,}", "... ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def fast_moving_avg(x: np.ndarray, window: int) -> np.ndarray:
    w = max(1, int(window))
    pad_l = w // 2
    pad_r = w - 1 - pad_l
    xp = np.pad(x.astype(np.float64, copy=False), (pad_l, pad_r), mode="constant")
    cs = np.concatenate(([0.0], np.cumsum(xp)))
    return ((cs[w:] - cs[:-w]) / float(w)).astype(np.float32)


def add_tone(buf_l: np.ndarray, buf_r: np.ndarray, t0: float, dur: float, fn) -> None:
    n = len(buf_l)
    i0 = max(0, int(t0 * SR))
    i1 = min(n, int((t0 + dur) * SR))
    if i1 <= i0:
        return
    lt = np.arange(i1 - i0, dtype=np.float32) / SR
    sig = fn(lt, dur)
    buf_l[i0:i1] += sig
    buf_r[i0:i1] += sig * 0.94


def synth_horror_score(scenes_meta: list[dict], total_dur: float, out_wav: Path) -> None:
    """Synthesize eerie midnight hill-station score: cello drone, rain, clock ticks, bell, whistle & sting."""
    n = int(math.ceil(total_dur * SR))
    t = np.arange(n, dtype=np.float32) / SR
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(1309)

    # 1. Deep haunting minor sub/cello drone (D1 + A1 + F2 slow swell)
    slow_lfo = 0.65 + 0.35 * np.sin(2.0 * np.pi * 0.06 * t)
    tension = np.zeros(n, dtype=np.float32)
    for sc in scenes_meta:
        i0 = max(0, int(sc["start_s"] * SR))
        i1 = min(n, int(sc["end_s"] * SR))
        sid = int(sc["id"])
        if sid <= 5:
            val = 0.55
        elif sid <= 13:
            val = 0.80
        elif sid <= 18:
            val = 1.05
        elif sid == 19:
            val = 0.35  # dawn calm
        else:
            val = 0.85  # chilling final twist
        tension[i0:i1] = val
    tension = fast_moving_avg(tension, SR * 2)

    drone = (
        np.sin(2.0 * np.pi * 36.71 * t) * 0.14
        + np.sin(2.0 * np.pi * 55.00 * t + 0.4 * np.sin(2.0 * np.pi * 0.18 * t)) * 0.09
        + np.sin(2.0 * np.pi * 73.42 * t) * 0.055 * slow_lfo
        + np.sin(2.0 * np.pi * 110.00 * t) * 0.025 * slow_lfo
        + np.sin(2.0 * np.pi * 77.78 * t) * 0.032 * np.clip(tension - 0.65, 0.0, 1.0)  # eerie Eb dissonance!
    ) * (0.65 + 0.35 * tension)
    left += drone
    right += drone * 0.96

    # 2. Night rain & cold mountain wind bed
    white = rng.standard_normal(n).astype(np.float32)
    rain = fast_moving_avg(white, 16) * 0.18
    wind_mod = 0.55 + 0.45 * np.sin(2.0 * np.pi * 0.09 * t + 0.5)
    wind = fast_moving_avg(white, 120) * 0.20 * wind_mod
    rain_env = np.ones(n, dtype=np.float32)
    for sc in scenes_meta:
        if sc["id"] in ("19", "20"):
            i0 = max(0, int(sc["start_s"] * SR))
            i1 = min(n, int(sc["end_s"] * SR))
            rain_env[i0:i1] = 0.25 if sc["id"] == "19" else 0.12
    rain_env = fast_moving_avg(rain_env, SR * 2)
    left += (rain + wind) * rain_env
    right += (np.roll(rain, 260) + np.roll(wind, 420)) * rain_env

    # 3. Haunting sparse minor flute / bansuri sighs (D minor pentatonic eerie notes)
    notes = [293.66, 349.23, 329.63, 277.18, 220.00, 261.63, 293.66]
    for k, sc in enumerate(scenes_meta):
        if sc["id"] in ("01", "02", "04", "06", "08", "11", "13", "19"):
            freq = notes[k % len(notes)] * (2.0 if sc["id"] == "19" else 1.0)
            t0 = sc["start_s"] + 2.2
            add_tone(
                left, right, t0, 5.2,
                lambda lt, d, f=freq: (
                    np.sin(2.0 * np.pi * (f + 2.0 * np.sin(2.0 * np.pi * 4.5 * lt)) * lt)
                    * np.maximum(0.0, np.sin(np.pi * lt / d)) ** 1.4 * 0.055
                ),
            )

    # 4. Story-synced SFX cues!
    sc_map = {sc["id"]: sc for sc in scenes_meta}

    # Heavy clock ticks in Scene 03 & Scene 09
    for sid, step in (("03", 1.25), ("09", 0.72)):
        if sid in sc_map:
            s = sc_map[sid]
            tt = s["start_s"] + 1.0
            while tt < s["end_s"] - 1.0:
                add_tone(left, right, tt, 0.09, lambda lt, d: np.sin(2.0 * np.pi * 920 * lt) * np.exp(-lt * 65) * 0.16)
                tt += step

    # Ghostly train whistle in Scenes 05, 10, 18
    for sid, offset in (("05", 3.0), ("10", 1.5), ("18", 4.0)):
        if sid in sc_map:
            t0 = sc_map[sid]["start_s"] + offset
            add_tone(
                left, right, t0, 3.8,
                lambda lt, d: (
                    (np.sin(2.0 * np.pi * 311.13 * lt) * 0.55 + np.sin(2.0 * np.pi * 392.0 * lt) * 0.45)
                    * np.maximum(0.0, np.sin(np.pi * lt / d)) ** 0.7 * 0.13
                ),
            )

    # Midnight brass station bell clangs in Scene 09
    if "09" in sc_map:
        b0 = sc_map["09"]["start_s"] + 1.8
        for k in range(3):
            add_tone(
                left, right, b0 + k * 2.1, 3.2,
                lambda lt, d: (
                    np.sin(2.0 * np.pi * 440.0 * lt) * np.exp(-lt * 1.4) * 0.14
                    + np.sin(2.0 * np.pi * 887.0 * lt) * np.exp(-lt * 2.4) * 0.08
                    + np.sin(2.0 * np.pi * 1335.0 * lt) * np.exp(-lt * 3.8) * 0.05
                ),
            )

    # Tense pulsing bass heartbeat during chase Scenes 14–17
    for sid in ("14", "15", "16", "17"):
        if sid in sc_map:
            s = sc_map[sid]
            tt = s["start_s"] + 0.4
            while tt < s["end_s"] - 0.6:
                add_tone(left, right, tt, 0.24, lambda lt, d: np.sin(2.0 * np.pi * 58 * lt) * np.exp(-lt * 14) * 0.22)
                add_tone(left, right, tt + 0.26, 0.22, lambda lt, d: np.sin(2.0 * np.pi * 50 * lt) * np.exp(-lt * 16) * 0.16)
                tt += 0.92

    # Final spine-chilling deep chord sting in Scene 20
    if "20" in sc_map:
        t0 = max(sc_map["20"]["start_s"], sc_map["20"]["end_s"] - 5.5)
        add_tone(
            left, right, t0, 5.5,
            lambda lt, d: (
                (np.sin(2.0 * np.pi * 55.0 * lt) * 0.20 + np.sin(2.0 * np.pi * 58.27 * lt) * 0.16
                 + np.sin(2.0 * np.pi * 233.08 * lt) * 0.07)
                * np.exp(-lt * 0.42)
            ),
        )

    # Fade in / out
    fi = min(n, int(1.5 * SR))
    fo = min(n, int(2.8 * SR))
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


def write_ass(scenes_meta: list[dict], lines_meta: list[dict], total_dur: float, out_path: Path) -> None:
    speaker_label = {
        "aarav": ("आरव", "&H0064D2FF&"),
        "meera": ("मीरा", "&H008D8DFF&"),
        "stationmaster": ("स्टेशन मास्टर", "&H009FFFB0&"),
    }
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
        "Style: Title,Noto Sans Devanagari,94,&H00E8F9F0,&H00FFFFFF,&H0008120E,&HAA000000,"
        "-1,0,0,0,100,100,0,0,1,3,4,5,120,120,0,1\n"
        "Style: Sub,Noto Sans Devanagari,40,&H009FFFB0,&H00FFFFFF,&H0008120E,&HAA000000,"
        "0,0,0,0,100,100,0,0,1,2,2,2,140,140,56,1\n"
        "Style: Cap,Noto Sans Devanagari,44,&H00F2F7FA,&H00FFFFFF,&H00080C14,&H99000000,"
        "0,0,0,0,100,100,0,0,1,3,2,2,120,120,46,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    ev: list[str] = [
        r"Dialogue: 1,0:00:00.35,0:00:04.40,Title,,0,0,0,,{\pos(960,420)\fad(550,650)}आधी रात का स्टेशन",
        r"Dialogue: 1,0:00:00.85,0:00:04.40,Sub,,0,0,0,,{\pos(960,520)\fad(550,650)}काला मोड़ • एक 3D डरावनी कहानी",
    ]
    for lm in lines_meta:
        sp = lm["speaker"]
        txt = esc_ass(lm["text"])
        if sp in speaker_label:
            name, col = speaker_label[sp]
            rendered = f"{{\\c{col}\\b1}}{name}: {{\\c&H00F2F7FA&\\b0}}{txt}"
        else:
            rendered = txt
        ev.append(
            f"Dialogue: 0,{fmt_ass(lm['start_s'])},{fmt_ass(lm['end_s'] + 0.22)},Cap,,0,0,0,,"
            f"{{\\fad(140,160)}}{rendered}"
        )
    g0 = max(0.0, total_dur - 4.5)
    ev.append(
        f"Dialogue: 1,{fmt_ass(g0)},{fmt_ass(total_dur)},Title,,0,0,0,,"
        r"{\pos(960,465)\fs78\c&H009FFFB0&\fad(600,800)}अगली बार... मत चूकना।"
    )
    out_path.write_text(header + "\n".join(ev) + "\n", encoding="utf-8")


def master_audio(voice_wav: Path, bgm_wav: Path, out_wav: Path, dur: float) -> dict:
    pre = out_wav.with_suffix(".pre.wav")
    fc = (
        f"[1:a]atrim=0:{dur:.3f},volume=0.82[bgm];"
        "[0:a]asplit=2[vs][vm];"
        "[bgm][vs]sidechaincompress=threshold=0.025:ratio=6:attack=35:release=450[dk];"
        "[vm][dk]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[mix]"
    )
    run_cmd([
        "ffmpeg", "-y", "-i", str(voice_wav), "-i", str(bgm_wav),
        "-filter_complex", fc, "-map", "[mix]", "-t", f"{dur:.3f}",
        "-ar", str(SR), "-ac", "2", str(pre),
    ])
    p1 = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(pre), "-af",
         "loudnorm=I=-14:TP=-1.0:LRA=9:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    stats = json.loads(re.search(r"\{\s*\"input_i\".*?\}", p1.stderr, re.S).group(0))
    ln = (
        f"loudnorm=I=-14:TP=-1.0:LRA=9:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true"
    )
    run_cmd(["ffmpeg", "-y", "-i", str(pre), "-af", ln, "-ar", str(SR), "-ac", "2", str(out_wav)])
    pre.unlink(missing_ok=True)
    pv = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(out_wav), "-af",
         "loudnorm=I=-14:TP=-1.0:LRA=9:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    return json.loads(re.search(r"\{\s*\"input_i\".*?\}", pv.stderr, re.S).group(0))


def main() -> int:
    script_path = Path("runs/aadhi_raat_ka_station/horror_video/script.json")
    work = Path("runs/aadhi_raat_ka_station/work")
    audio_dir = work / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    piper_bin = Path(".venv/bin/piper")
    hi_model = Path("assets/voices/hi_IN-priyamvada-medium.onnx")
    script = json.loads(script_path.read_text(encoding="utf-8"))

    print("[1/4] Synthesizing 20-scene 4-voice Hindi narration with Piper + FFmpeg FX...")
    cursor = 2.0
    concat_parts: list[Path | float] = [cursor]
    scenes_meta: list[dict] = []
    lines_meta: list[dict] = []

    for si, sc in enumerate(script["scenes"]):
        sc_start = 0.0 if si == 0 else cursor
        for li, d in enumerate(sc["dialogue"]):
            sp = d["speaker"]
            txt = clean_tts_text(d["text"])
            tag = f"sc{sc['id']}_l{li:02d}_{sp}"
            raw_w = audio_dir / f"{tag}_raw.wav"
            std_w = audio_dir / f"{tag}.wav"
            if not std_w.exists():
                proc = subprocess.run(
                    [str(piper_bin), "--model", str(hi_model),
                     "--length_scale", "1.06", "--sentence_silence", "0.28",
                     "--output_file", str(raw_w)],
                    input=txt, text=True, capture_output=True, check=False,
                )
                if proc.returncode != 0:
                    raise RuntimeError(f"Piper failed on {tag}: {proc.stderr}")
                fx = VOICE_FX.get(sp, "aresample=48000")
                run_cmd(["ffmpeg", "-y", "-i", str(raw_w), "-af", fx, "-ar", str(SR), "-ac", "1", str(std_w)])
                raw_w.unlink(missing_ok=True)
            dur = ffprobe_duration(std_w)
            lines_meta.append({
                "id": tag,
                "scene": sc["id"],
                "speaker": sp,
                "text": txt,
                "start_s": round(cursor, 3),
                "end_s": round(cursor + dur, 3),
            })
            concat_parts.append(std_w)
            pause = 0.45 if li < len(sc["dialogue"]) - 1 else (1.15 if si < len(script["scenes"]) - 1 else 4.5)
            concat_parts.append(pause)
            cursor += dur + pause
        scenes_meta.append({
            "id": sc["id"],
            "title": sc["title"],
            "start_s": round(sc_start, 3),
            "end_s": round(cursor, 3),
        })
        print(f"      [sc{sc['id']}] {sc_start:6.1f}s -> {cursor:6.1f}s  ({sc['title']})")

    voice_full = audio_dir / "voice_full.wav"
    chunks: list[np.ndarray] = []
    for item in concat_parts:
        if isinstance(item, float):
            chunks.append(np.zeros(int(round(item * SR)), dtype=np.int16))
        else:
            with wave.open(str(item), "rb") as wf:
                chunks.append(np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16))
    with wave.open(str(voice_full), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(np.concatenate(chunks).tobytes())

    actual_dur = ffprobe_duration(voice_full)
    scenes_meta[-1]["end_s"] = round(actual_dur, 3)
    print(f"      TOTAL DURATION: {actual_dur:.2f}s ({actual_dur/60:.2f} min)")

    print("[2/4] Synthesizing eerie horror soundtrack + clock/bell/whistle/heartbeat SFX...")
    bgm_wav = audio_dir / "horror_score.wav"
    synth_horror_score(scenes_meta, actual_dur, bgm_wav)

    print("[3/4] Mastering voice + ducked horror score to -14 LUFS...")
    master_wav = audio_dir / "master_14lufs.wav"
    stats = master_audio(voice_full, bgm_wav, master_wav, actual_dur)
    print(f"      Verified loudness: I={stats.get('input_i')} LUFS, TP={stats.get('input_tp')} dBTP")

    print("[4/4] Writing timeline.json & horror_hi.ass...")
    timeline = {
        "title": script["title"],
        "duration": round(actual_dur, 3),
        "scenes": scenes_meta,
        "lines": lines_meta,
    }
    (work / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    write_ass(scenes_meta, lines_meta, actual_dur, work / "horror_hi.ass")
    print("HORROR AUDIO + TIMELINE READY!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
