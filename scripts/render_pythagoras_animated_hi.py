#!/usr/bin/env python3
"""Render an animated 9:16 Hindi Pythagoras Theorem Short (1080x1920, 30fps).

Features:
- Real frame-by-frame vector-style animation (drawing right triangle, 3-4-5 area squares
  expanding with ease-out cubic curves, hypotenuse glow pulse, particle background)
- Native local Hindi narration via Piper TTS (hi_IN-priyamvada-medium)
- Synthesized gentle ambient BGM bed looped seamlessly with fade-in/out
- Speech-triggered sidechaincompress auto-ducking + two-pass EBU R128 mastering (-14 LUFS, -1.0 dBTP)
- HarfBuzz Devanagari-safe ASS titles & active-word captions (Noto Sans Devanagari)
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

WIDTH = 1080
HEIGHT = 1920
FPS = 30
SR = 48000
FONT_HI = "Noto Sans Devanagari"

SCENES = [
    {
        "id": "s1",
        "kind": "intro",
        "narration": "एक्सीलेंस ट्यूशन सेंटर में आपका स्वागत है। आज हम पाइथागोरस प्रमेय को एक मिनट से भी कम समय में समझेंगे।",
        "headline": "पाइथागोरस प्रमेय",
        "sub": "कक्षा 10 गणित • आसान दृश्य विधि",
    },
    {
        "id": "s2",
        "kind": "triangle",
        "narration": "यह नियम केवल समकोण त्रिभुज पर लागू होता है, जहाँ एक कोण नब्बे डिग्री का होता है। सबसे लंबी भुजा को कर्ण कहते हैं।",
        "headline": "समकोण त्रिभुज",
        "sub": "लंब² + आधार² = कर्ण²",
    },
    {
        "id": "s3",
        "kind": "squares",
        "narration": "मान लीजिए दो भुजाएँ तीन और चार इकाई हैं। तीन का वर्ग नौ, और चार का वर्ग सोलह। दोनों को जोड़ें तो पच्चीस मिलता है।",
        "headline": "3² + 4² = 9 + 16 = 25",
        "sub": "तीनों भुजाओं पर बने वर्गों का क्षेत्रफल",
    },
    {
        "id": "s4",
        "kind": "solve",
        "narration": "पच्चीस का वर्गमूल पाँच है, यानी कर्ण की लंबाई पाँच होगी! इस वीडियो को सेव करें और कमेंट में बताएँ, छह और आठ के लिए कर्ण क्या होगा?",
        "headline": "c = √25 = 5",
        "sub": "अभ्यास: a = 6, b = 8 → c = ?",
    },
]

# Color palette (deep night slate + royal blue + amber gold + emerald + cyan)
BG_TOP = (8, 18, 38)
BG_BOT = (18, 42, 86)
AMBER = (245, 158, 11)
CYAN = (56, 189, 248)
EMERALD = (16, 185, 129)
ROSE = (244, 63, 94)
WHITE = (248, 250, 252)
SLATE = (148, 163, 184)


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")
    return proc


def ffprobe_duration(path: Path) -> float:
    proc = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    return float(proc.stdout.strip())


def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def ease_in_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 3 * x * x - 2 * x * x * x


def make_base_gradient() -> Image.Image:
    y = np.linspace(0.0, 1.0, HEIGHT, dtype=np.float32)[:, None]
    r = (BG_TOP[0] + (BG_BOT[0] - BG_TOP[0]) * y).astype(np.uint8)
    g = (BG_TOP[1] + (BG_BOT[1] - BG_TOP[1]) * y).astype(np.uint8)
    b = (BG_TOP[2] + (BG_BOT[2] - BG_TOP[2]) * y).astype(np.uint8)
    arr = np.repeat(np.stack([r, g, b], axis=2), WIDTH, axis=1)
    img = Image.fromarray(arr)
    draw = ImageDraw.Draw(img, "RGBA")
    for gx in range(0, WIDTH, 90):
        draw.line([(gx, 0), (gx, HEIGHT)], fill=(255, 255, 255, 14), width=1)
    for gy in range(0, HEIGHT, 90):
        draw.line([(0, gy), (WIDTH, gy)], fill=(255, 255, 255, 14), width=1)
    return img


def lerp_pt(p1: tuple[float, float], p2: tuple[float, float], t: float) -> tuple[float, float]:
    return (p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t)


def draw_particles(draw: ImageDraw.ImageDraw, global_t: float) -> None:
    rng_seeds = [
        (0.11, 0.14, 5, 0.4),
        (0.86, 0.18, 4, 0.6),
        (0.22, 0.42, 3, 0.5),
        (0.78, 0.55, 6, 0.3),
        (0.15, 0.72, 4, 0.55),
        (0.90, 0.78, 5, 0.45),
        (0.45, 0.12, 3, 0.65),
        (0.62, 0.88, 4, 0.35),
    ]
    for fx, fy, rad, spd in rng_seeds:
        px = fx * WIDTH + math.sin(global_t * spd + fx * 10) * 26
        py = fy * HEIGHT + math.cos(global_t * spd * 0.8 + fy * 12) * 22
        alpha = int(55 + 40 * math.sin(global_t * 1.8 + fx * 20))
        draw.ellipse([px - rad, py - rad, px + rad, py + rad], fill=(*AMBER, alpha))


def render_frame(
    base_bg: Image.Image,
    kind: str,
    local_t: float,
    scene_dur: float,
    global_t: float,
    total_dur: float,
) -> np.ndarray:
    img = base_bg.copy()
    draw = ImageDraw.Draw(img, "RGBA")
    draw_particles(draw, global_t)

    # Top glowing decorative ring
    cx_ring, cy_ring = WIDTH // 2, 920
    p = local_t / max(0.1, scene_dur)

    # True-proportion 3-4-5 triangle (unit = 70px) so all 3 outward squares are exact squares
    unit = 70.0
    ax, ay = 395.0, 1090.0  # right-angle vertex (90°)
    bx, by = ax + 3 * unit, ay  # base = 3 units (210 px) -> x=605
    cx, cy = ax, ay - 4 * unit  # height = 4 units (280 px) -> y=810
    # Hypotenuse BC length = 5 units (350 px); p3=(885,880), p4=(675,600)

    if kind == "intro":
        # Pulsing concentric geometry rings + spinning triangle outline
        for r_idx, rad in enumerate((250, 320, 395)):
            pulse = 1.0 + 0.03 * math.sin(global_t * 2.2 + r_idx)
            rr = rad * pulse
            alpha = 90 - r_idx * 22
            col = AMBER if r_idx == 0 else CYAN
            draw.ellipse(
                [cx_ring - rr, cy_ring - rr, cx_ring + rr, cy_ring + rr],
                outline=(*col, alpha),
                width=4,
            )
        # Animated rotating glowing right-triangle emblem
        prog = ease_out_cubic(min(1.0, local_t / 1.4))
        angle = 0.08 * math.sin(global_t * 1.3)
        em_pts = [(-130, 110), (130, 110), (-130, -150)]
        rot_pts = []
        for dx, dy in em_pts:
            rx = cx_ring + (dx * math.cos(angle) - dy * math.sin(angle)) * prog
            ry = cy_ring + (dx * math.sin(angle) + dy * math.cos(angle)) * prog
            rot_pts.append((rx, ry))
        draw.polygon(rot_pts, fill=(*AMBER, 42), outline=(*AMBER, 240), width=8)
        # Right angle mark
        if prog > 0.7:
            sq = 28
            draw.rectangle(
                [
                    cx_ring - 130 * prog,
                    cy_ring + 110 * prog - sq,
                    cx_ring - 130 * prog + sq,
                    cy_ring + 110 * prog,
                ],
                outline=(*EMERALD, 235),
                width=5,
            )

    elif kind == "triangle":
        # Draw base, height, then glowing hypotenuse sequentially
        t_base = ease_out_cubic(min(1.0, local_t / 0.8))
        t_hgt = ease_out_cubic(min(1.0, max(0.0, (local_t - 0.55) / 0.9)))
        t_hyp = ease_out_cubic(min(1.0, max(0.0, (local_t - 1.35) / 1.1)))
        t_fill = ease_in_out(min(1.0, max(0.0, (local_t - 2.0) / 0.9)))

        if t_fill > 0:
            draw.polygon([(ax, ay), (bx, by), (cx, cy)], fill=(*CYAN, int(48 * t_fill)))

        # Side a (base) - Cyan
        p_b = lerp_pt((ax, ay), (bx, by), t_base)
        draw.line([(ax, ay), p_b], fill=(*CYAN, 255), width=12)

        # Side b (height) - Emerald
        if t_hgt > 0:
            p_c = lerp_pt((ax, ay), (cx, cy), t_hgt)
            draw.line([(ax, ay), p_c], fill=(*EMERALD, 255), width=12)

        # 90° right-angle symbol
        if t_hgt > 0.3:
            rs = 38
            draw.rectangle([ax, ay - rs, ax + rs, ay], outline=(*WHITE, 230), width=5)

        # Side c (hypotenuse) - Glowing Amber pulse
        if t_hyp > 0:
            p_h = lerp_pt((bx, by), (cx, cy), t_hyp)
            glow_w = int(20 + 6 * math.sin(global_t * 5.0))
            draw.line([(bx, by), p_h], fill=(*AMBER, 90), width=glow_w)
            draw.line([(bx, by), p_h], fill=(*AMBER, 255), width=12)

        # Vertex dots
        for vx, vy, col in ((ax, ay, WHITE), (bx, by, CYAN), (cx, cy, EMERALD)):
            draw.ellipse([vx - 10, vy - 10, vx + 10, vy + 10], fill=(*col, 255))

    elif kind in ("squares", "solve"):
        # Full 3-4-5 triangle with TRUE outward expanding area squares (9, 16, 25!)
        if kind == "squares":
            s_a = ease_out_cubic(min(1.0, local_t / 1.1))
            s_b = ease_out_cubic(min(1.0, max(0.0, (local_t - 0.9) / 1.1)))
            s_c = ease_out_cubic(min(1.0, max(0.0, (local_t - 2.1) / 1.3)))
        else:
            s_a = s_b = s_c = 1.0

        # Square on base a (3x3 = 9) downward from AB
        if s_a > 0:
            h_a = 3 * unit * s_a
            poly_a = [(ax, ay), (bx, by), (bx, ay + h_a), (ax, ay + h_a)]
            draw.polygon(poly_a, fill=(*CYAN, 68), outline=(*CYAN, 235), width=5)
            if s_a > 0.7:
                for k in (1, 2):
                    draw.line(
                        [(ax + k * unit, ay), (ax + k * unit, ay + h_a)], fill=(*CYAN, 130), width=2
                    )
                    draw.line(
                        [(ax, ay + k * unit * s_a), (bx, ay + k * unit * s_a)],
                        fill=(*CYAN, 130),
                        width=2,
                    )

        # Square on height b (4x4 = 16) leftward from AC (TRUE square: side = 4 * unit)
        if s_b > 0:
            w_b = 4 * unit * s_b
            poly_b = [(ax, ay), (ax, cy), (ax - w_b, cy), (ax - w_b, ay)]
            draw.polygon(poly_b, fill=(*EMERALD, 68), outline=(*EMERALD, 235), width=5)
            if s_b > 0.7:
                for k in (1, 2, 3):
                    draw.line(
                        [(ax - w_b * k / 4, cy), (ax - w_b * k / 4, ay)],
                        fill=(*EMERALD, 130),
                        width=2,
                    )
                    draw.line(
                        [(ax - w_b, ay - k * unit), (ax, ay - k * unit)],
                        fill=(*EMERALD, 130),
                        width=2,
                    )

        # Square on hypotenuse c (5x5 = 25) outward upper-right from BC (TRUE square: side = 5 * unit)
        if s_c > 0:
            nx, ny = 4.0 / 5.0, -3.0 / 5.0
            scale_c = 5 * unit * s_c
            p1, p2 = (cx, cy), (bx, by)
            p3 = (bx + nx * scale_c, by + ny * scale_c)
            p4 = (cx + nx * scale_c, cy + ny * scale_c)
            glow = 95 if kind == "solve" else 72
            draw.polygon([p1, p2, p3, p4], fill=(*AMBER, glow), outline=(*AMBER, 255), width=6)
            if s_c > 0.75:
                for k in range(1, 5):
                    f = k / 5.0
                    draw.line([lerp_pt(p1, p2, f), lerp_pt(p4, p3, f)], fill=(*AMBER, 135), width=2)
                    draw.line([lerp_pt(p1, p4, f), lerp_pt(p2, p3, f)], fill=(*AMBER, 135), width=2)

        # Crisp triangle on top
        draw.polygon([(ax, ay), (bx, by), (cx, cy)], fill=(15, 23, 42, 185))
        draw.line([(ax, ay), (bx, by)], fill=(*CYAN, 255), width=10)
        draw.line([(ax, ay), (cx, cy)], fill=(*EMERALD, 255), width=10)
        hyp_w = int(16 + 5 * math.sin(global_t * 5.0)) if kind == "solve" else 11
        draw.line([(bx, by), (cx, cy)], fill=(*AMBER, 255), width=hyp_w)
        draw.rectangle([ax, ay - 36, ax + 36, ay], outline=(*WHITE, 230), width=4)

        if kind == "solve":
            # Celebration expanding pulse ring around solved equation badge
            ring_p = (local_t % 2.0) / 2.0
            rr = 260 + ring_p * 190
            draw.ellipse(
                [WIDTH // 2 - rr, 1440 - rr * 0.3, WIDTH // 2 + rr, 1440 + rr * 0.3],
                outline=(*EMERALD, int(130 * (1.0 - ring_p))),
                width=5,
            )

    # Global progress bar across bottom edge
    bar_w = int(WIDTH * max(0.0, min(1.0, global_t / max(0.1, total_dur))))
    draw.rectangle([0, HEIGHT - 14, WIDTH, HEIGHT], fill=(255, 255, 255, 35))
    draw.rectangle([0, HEIGHT - 14, bar_w, HEIGHT], fill=(*AMBER, 255))

    _ = p
    return np.asarray(img, dtype=np.uint8)


def synth_ambient_bgm(out_wav: Path, duration_s: float = 16.0) -> None:
    """Synthesize a warm, subtle copyright-free ambient chord loop (C - Am - F - G)."""
    chords = [
        [261.63, 329.63, 392.00],  # C major
        [220.00, 261.63, 329.63],  # A minor
        [174.61, 220.00, 261.63],  # F major
        [196.00, 246.94, 293.66],  # G major
    ]
    n_samples = int(duration_s * SR)
    t = np.arange(n_samples, dtype=np.float32) / SR
    seg = duration_s / len(chords)
    audio = np.zeros(n_samples, dtype=np.float32)

    for idx, freqs in enumerate(chords):
        mask = (t >= idx * seg) & (t < (idx + 1) * seg)
        lt = t[mask] - idx * seg
        env = np.sin(np.pi * lt / seg) ** 0.7
        pad = np.zeros_like(lt)
        for f in freqs:
            pad += np.sin(2.0 * np.pi * f * lt) * 0.14
            pad += np.sin(2.0 * np.pi * (f * 2.0) * lt) * 0.03
        # Gentle soft pulse arpeggio
        arp_freq = freqs[int(0) % len(freqs)] * 2.0
        arp = np.sin(2.0 * np.pi * arp_freq * lt) * np.exp(-(lt % 0.5) * 8.0) * 0.05
        audio[mask] = (pad + arp) * env

    # Stereo width via slight phase offset on right channel
    right = np.roll(audio, 480)
    stereo = np.stack([audio, right], axis=1)
    stereo = np.clip(stereo, -0.95, 0.95)
    pcm = (stereo * 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def master_audio_two_pass(
    voice_wav: Path,
    bgm_loop_wav: Path,
    out_wav: Path,
    total_dur: float,
) -> dict[str, str]:
    """Mix voice + looped BGM with sidechaincompress auto-ducking & two-pass -14 LUFS loudnorm."""
    pre_mix = out_wav.with_suffix(".premix.wav")
    fade_out_start = max(0.0, total_dur - 1.8)
    fc_mix = (
        f"[1:a]atrim=0:{total_dur:.3f},afade=t=in:st=0:d=1.0,"
        f"afade=t=out:st={fade_out_start:.3f}:d=1.8,volume=0.22[bgm];"
        "[0:a]asplit=2[vo_sc][vo_main];"
        "[bgm][vo_sc]sidechaincompress=threshold=0.03:ratio=7:attack=30:release=380[ducked];"
        "[vo_main][ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[mix]"
    )
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(voice_wav),
            "-stream_loop",
            "-1",
            "-i",
            str(bgm_loop_wav),
            "-filter_complex",
            fc_mix,
            "-map",
            "[mix]",
            "-t",
            f"{total_dur:.3f}",
            "-ar",
            str(SR),
            "-ac",
            "2",
            str(pre_mix),
        ]
    )

    # Pass 1: measure EBU R128 loudness stats
    p1 = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(pre_mix),
            "-af",
            "loudnorm=I=-14:TP=-1.0:LRA=7:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    m = re.search(r"\{\s*\"input_i\".*?\}", p1.stderr, re.S)
    if not m:
        raise RuntimeError(f"Could not parse loudnorm pass-1 JSON:\n{p1.stderr[-600:]}")
    stats = json.loads(m.group(0))

    # Pass 2: linear two-pass loudnorm master to -14 LUFS / -1.0 dBTP
    ln_filter = (
        f"loudnorm=I=-14:TP=-1.0:LRA=7:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true"
    )
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(pre_mix),
            "-af",
            ln_filter,
            "-ar",
            str(SR),
            "-ac",
            "2",
            str(out_wav),
        ]
    )
    pre_mix.unlink(missing_ok=True)

    # Verify mastered loudness
    pv = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(out_wav),
            "-af",
            "loudnorm=I=-14:TP=-1.0:LRA=7:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    mv = re.search(r"\{\s*\"input_i\".*?\}", pv.stderr, re.S)
    return json.loads(mv.group(0)) if mv else {}


def fmt_ass(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def esc_ass(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def write_full_ass(scene_timings: list[tuple[dict, float, float]], out_path: Path) -> None:
    """Write brand badge, scene headlines, diagram labels, and active-word Hindi captions."""
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {WIDTH}\n"
        f"PlayResY: {HEIGHT}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{FONT_HI},52,&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,"
        "-1,0,0,0,100,100,0,0,1,4,2,5,70,70,0,1\n"
        f"Style: Cap,{FONT_HI},54,&H00FFFFFF,&H000B9EF5,&H00000000,&H99000000,"
        "-1,0,0,0,100,100,0,0,1,5,2,2,70,70,220,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events: list[str] = []
    total_end = fmt_ass(scene_timings[-1][2])
    # Persistent brand header
    events.append(
        f"Dialogue: 0,0:00:00.00,{total_end},Default,,0,0,0,,"
        r"{\pos(540,120)\fs36\b1\c&H000B9EF5&}Excellence Tuition Centre"
    )

    for sc, t0, t1 in scene_timings:
        s0, s1 = fmt_ass(t0), fmt_ass(t1)
        events.append(
            f"Dialogue: 0,{s0},{s1},Default,,0,0,0,,"
            f"{{\\pos(540,280)\\fs74\\b1\\c&H00FFFFFF&\\fad(220,180)}}{esc_ass(sc['headline'])}"
        )
        events.append(
            f"Dialogue: 0,{s0},{s1},Default,,0,0,0,,"
            f"{{\\pos(540,378)\\fs40\\c&H00F8E59C&\\fad(260,180)}}{esc_ass(sc['sub'])}"
        )

        # Crisp diagram annotations aligned to true-proportion triangle/squares geometry
        if sc["kind"] == "triangle":
            events.append(
                f"Dialogue: 0,{fmt_ass(t0 + 0.6)},{s1},Default,,0,0,0,,"
                r"{\pos(500,1148)\fs42\b1\c&H00F8BD38&}आधार (a)"
            )
            events.append(
                f"Dialogue: 0,{fmt_ass(t0 + 1.1)},{s1},Default,,0,0,0,,"
                r"{\pos(278,950)\fs42\b1\c&H0081B910&}लंब (b)"
            )
            events.append(
                f"Dialogue: 0,{fmt_ass(t0 + 1.8)},{s1},Default,,0,0,0,,"
                r"{\pos(605,910)\fs46\b1\c&H000B9EF5&}कर्ण (c)"
            )
        elif sc["kind"] in ("squares", "solve"):
            events.append(
                f"Dialogue: 0,{fmt_ass(t0 + (0.7 if sc['kind'] == 'squares' else 0.0))},{s1},Default,,0,0,0,,"
                r"{\pos(500,1195)\fs46\b1\c&H00FFFFFF&}3² = 9"
            )
            events.append(
                f"Dialogue: 0,{fmt_ass(t0 + (1.6 if sc['kind'] == 'squares' else 0.0))},{s1},Default,,0,0,0,,"
                r"{\pos(255,950)\fs48\b1\c&H00FFFFFF&}4² = 16"
            )
            events.append(
                f"Dialogue: 0,{fmt_ass(t0 + (2.7 if sc['kind'] == 'squares' else 0.0))},{s1},Default,,0,0,0,,"
                r"{\pos(640,845)\fs54\b1\c&H00FFFFFF&}5² = 25"
            )
        if sc["kind"] == "solve":
            events.append(
                f"Dialogue: 0,{s0},{s1},Default,,0,0,0,,"
                r"{\pos(540,1445)\fs58\b1\c&H00B7E76E&\fad(200,150)}a² + b² = c²  →  c = 5 ✓"
            )

        # Active-word Hindi captions distributed cleanly over the spoken duration
        words = sc["narration"].split()
        usable = max(0.5, (t1 - t0) - 0.5)
        weights = [max(1, len(w)) + (2 if w.endswith(("।", ",", "!")) else 0) for w in words]
        total_w = float(sum(weights))
        chunks = [words[i : i + 5] for i in range(0, len(words), 5)]
        w_cursor = t0 + 0.15
        for chunk in chunks:
            chunk_times: list[tuple[str, float, float]] = []
            for word in chunk:
                wt = max(1, len(word)) + (2 if word.endswith(("।", ",", "!")) else 0)
                span = usable * (wt / total_w)
                chunk_times.append((word, w_cursor, w_cursor + span))
                w_cursor += span
            for ai, (_, ws, we) in enumerate(chunk_times):
                parts = []
                for idx, (word, _, _) in enumerate(chunk_times):
                    ew = esc_ass(word)
                    if idx == ai:
                        parts.append(f"{{\\c&H000B9EF5&}}{ew}{{\\c&H00FFFFFF&}}")
                    else:
                        parts.append(ew)
                events.append(
                    f"Dialogue: 0,{fmt_ass(ws)},{fmt_ass(we)},Cap,,0,0,0,,{' '.join(parts)}"
                )

    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def main() -> int:
    work = Path("runs/pythagoras_animated_hi")
    audio_dir = work / "audio"
    out_dir = work / "outputs"
    audio_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    piper_bin = Path(".venv/bin/piper")
    hi_model = Path("assets/voices/hi_IN-priyamvada-medium.onnx")
    if not piper_bin.exists() or not hi_model.exists():
        raise RuntimeError("Run scripts/setup_piper.py first to download hi_IN-priyamvada-medium.")

    print("[1/5] Synthesizing Hindi narration via local Piper TTS...")
    scene_wavs: list[Path] = []
    scene_timings: list[tuple[dict, float, float]] = []
    cursor = 0.0
    for sc in SCENES:
        raw_wav = audio_dir / f"{sc['id']}_raw.wav"
        std_wav = audio_dir / f"{sc['id']}.wav"
        proc = subprocess.run(
            [str(piper_bin), "--model", str(hi_model), "--output_file", str(raw_wav)],
            input=sc["narration"],
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Piper failed: {proc.stderr}")
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(raw_wav),
                "-af",
                "apad=pad_dur=0.45",
                "-ar",
                str(SR),
                "-ac",
                "1",
                str(std_wav),
            ]
        )
        raw_wav.unlink(missing_ok=True)
        dur = ffprobe_duration(std_wav)
        scene_wavs.append(std_wav)
        scene_timings.append((sc, cursor, cursor + dur))
        print(f"      [{sc['id']}] {dur:.2f}s")
        cursor += dur

    total_dur = cursor
    voice_track = audio_dir / "voice_full.wav"
    inputs: list[str] = []
    labels: list[str] = []
    for i, w in enumerate(scene_wavs):
        inputs.extend(["-i", str(w)])
        labels.append(f"[{i}:a]")
    run_cmd(
        [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            f"{''.join(labels)}concat=n={len(scene_wavs)}:v=0:a=1[vo]",
            "-map",
            "[vo]",
            "-ar",
            str(SR),
            "-ac",
            "1",
            str(voice_track),
        ]
    )

    print("[2/5] Generating copyright-free ambient BGM + ducking + two-pass -14 LUFS master...")
    bgm_wav = audio_dir / "bgm_loop.wav"
    master_wav = audio_dir / "master_14lufs.wav"
    synth_ambient_bgm(bgm_wav, duration_s=16.0)
    verify_stats = master_audio_two_pass(voice_track, bgm_wav, master_wav, total_dur)
    print(
        f"      Verified loudness: I={verify_stats.get('input_i')} LUFS, "
        f"TP={verify_stats.get('input_tp')} dBTP"
    )

    print("[3/5] Writing HarfBuzz Devanagari ASS overlay & captions...")
    ass_path = work / "overlays_hi.ass"
    write_full_ass(scene_timings, ass_path)

    print(f"[4/5] Rendering animated 1080x1920 @ {FPS}fps video ({total_dur:.2f}s)...")
    final_mp4 = out_dir / "etc_pythagoras_animated_hi_9x16.mp4"
    safe_ass = str(ass_path.resolve()).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    ff = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{WIDTH}x{HEIGHT}",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-i",
            str(master_wav),
            "-vf",
            f"ass='{safe_ass}',format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "21",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(final_mp4),
        ],
        stdin=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert ff.stdin is not None
    base_bg = make_base_gradient()
    for sc, t0, t1 in scene_timings:
        n_frames = max(1, int(round((t1 - t0) * FPS)))
        s_dur = max(0.1, t1 - t0)
        for fi in range(n_frames):
            lt = fi / FPS
            gt = t0 + lt
            frame = render_frame(base_bg, sc["kind"], lt, s_dur, gt, total_dur)
            ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    stderr_out = ff.stderr.read().decode("utf-8", errors="replace") if ff.stderr else ""
    if ff.wait() != 0:
        raise RuntimeError(f"FFmpeg encode failed:\n{stderr_out[-1200:]}")

    size_mb = final_mp4.stat().st_size / (1024 * 1024)
    print(f"[5/5] DONE! {final_mp4} ({ffprobe_duration(final_mp4):.2f}s, {size_mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
