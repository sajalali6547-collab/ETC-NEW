#!/usr/bin/env python3
"""Render the 9-beat Assamese YouTube lesson: 'Brahmaputra River: 5 Exam Traps' (1920x1080).

Strictly local, zero paid APIs:
- Native Assamese TTS: sulabhkatiyar/indic-tiny-tts-assamese (ONNX Runtime, 24 kHz)
- Editorial 12fps infographic motion inside 30fps output (Vox-style map route, animated bars,
  island scale circles, flowing tributary arrows, checklist reveals, screenshot cheat sheet)
- Audio mastering: synthesized ambient pad + sidechaincompress auto-ducking + two-pass EBU R128
  linear loudnorm verified to -14.0 LUFS / -1.0 dBTP
- Typography: HarfBuzz libass + Noto Sans Bengali for flawless Assamese conjuncts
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

WIDTH = 1920
HEIGHT = 1080
ANIM_FPS = 12  # Intentional Vox-style editorial motion inside 30fps output
OUT_FPS = 30
SR = 48000
FONT_AS = "Noto Sans Bengali"

# Palette (Assam river deep navy/teal + golden Brahmaputra amber + Gamosa crimson + emerald)
NAVY_DARK = (9, 20, 38)
NAVY_MID = (15, 34, 62)
TEAL_DEEP = (13, 66, 72)
AMBER = (245, 158, 11)
AMBER_LIGHT = (252, 211, 77)
CRIMSON = (159, 28, 38)
EMERALD = (16, 185, 129)
CYAN = (56, 189, 248)
WHITE = (248, 250, 252)
MUTED = (203, 213, 225)
RED_X = (239, 68, 68)

BEATS: list[dict[str, str]] = [
    {
        "id": "b01_hook",
        "kind": "hook",
        "narration": (
            "ADRE তিনি দশমিক শূন্য পৰীক্ষাত বহাৰ আগতে আপুনি ক'ব পাৰিবনে — বগীবিল নে ডক্তৰ ভূপেন হাজৰিকা সেতু, "
            "কোনখন দলং দীঘল? আৰু একেটা প্ৰশ্নতে অলপ ঘূৰাই দিলে যদি আপুনি ৰে'ল-কাম-পথ বুলি পঢ়ে, "
            "তেন্তে উত্তৰ সলনি হ'ব পাৰে!"
        ),
    },
    {
        "id": "b02_turn",
        "kind": "turn",
        "narration": (
            "আজিৰ ভিডিঅ'ত আমি ব্ৰহ্মপুত্ৰ নদীৰ এনে ৫টা প্ৰশ্নৰ ফান্দ ভাঙিম যিবোৰ ADRE, অসম পুলিচ, "
            "TET আৰু APSC পৰীক্ষাত বাৰে বাৰে ওলায় — যাতে আপোনাৰ এটাও সহজ নম্বৰ নাকাটে। "
            "পোনপটীয়াকৈ ১ নম্বৰ ফান্দলৈ যাওঁ।"
        ),
    },
    {
        "id": "b03_bridges",
        "kind": "bridges",
        "narration": (
            "প্ৰথম ফান্দ হ'ল দলং। যেতিয়া প্ৰশ্নত দীৰ্ঘতম পথ দলং বুলি সুধিব, উত্তৰ হ'ব ডক্তৰ ভূপেন হাজৰিকা সেতু, "
            "অৰ্থাৎ ধলা-শদিয়া দলং। ইয়াৰ দৈৰ্ঘ্য ৯.১৫ কিলোমিটাৰ, আৰু মনত ৰাখিব — এইখন মূল ব্ৰহ্মপুত্ৰ নহয়, "
            "ব্ৰহ্মপুত্ৰৰ প্ৰধান উপনৈ লোহিত নদীৰ ওপৰত নিৰ্মিত। কিন্তু যেতিয়া প্ৰশ্নত ভাৰতৰ দীৰ্ঘতম ৰে'ল-কাম-পথ "
            "দলং বুলি সুধিব, তেতিয়া উত্তৰ সলনি হৈ যাব — বগীবিল দলং। ডিব্ৰুগড় আৰু ধেমাজিক সংযোগ কৰা বগীবিল "
            "দলঙৰ দৈৰ্ঘ্য ৪.৯৪ কিলোমিটাৰ, আৰু ২০১৮ চনৰ ২৫ ডিচেম্বৰত ইয়াক মুকলি কৰা হৈছিল। আৰু যদি সোধে অসমত "
            "ব্ৰহ্মপুত্ৰৰ ওপৰত নিৰ্মিত প্ৰথমখন ৰে'ল-কাম-পথ দলং কোনখন, তেতিয়া উত্তৰ হ'ব গুৱাহাটীৰ শৰাইঘাট দলং, "
            "যিখন ১৯৬২ চনত মুকলি হৈছিল।"
        ),
    },
    {
        "id": "b04_map",
        "kind": "map",
        "narration": (
            "দ্বিতীয় ফান্দ — একেখন নদী, কিন্তু চাৰিটা নাম! ব্ৰহ্মপুত্ৰ নদীৰ উৎপত্তি তিব্বতৰ মানস সৰোবৰৰ ওচৰৰ "
            "কৈলাশ পৰ্বতশ্ৰেণীৰ চেমায়ুংডুং হিমবাহৰ পৰা। তিব্বতত ইয়াক য়াৰ্লুং চাংপো বোলা হয়। তাৰ পিছত হিমালয়ৰ "
            "পূব প্ৰান্তত থকা নামচা বাৰৱা পৰ্বতৰ কাষত তীক্ষ্ণ ইউ-টাৰ্ণ লৈ নদীখন অৰুণাচল প্ৰদেশত সোমায়। "
            "অৰুণাচলত ইয়াৰ নাম চিয়াং বা দিহাং। শদিয়াৰ ওচৰত দিবাং আৰু লোহিতৰ সৈতে মিলিত হোৱাৰ পিছতহে ই "
            "ব্ৰহ্মপুত্ৰ নাম পায়। মুঠ দৈৰ্ঘ্য প্ৰায় ২,৯০০ কিলোমিটাৰ — ভাৰতত প্ৰায় ৯১৬ কিলোমিটাৰ, আৰু অসমত প্ৰায় "
            "৭২০ কিলোমিটাৰ। শেষত ধুবুৰীৰ মাজেৰে বাংলাদেশত প্ৰৱেশ কৰি তিস্তা নদীৰ লগত লগ হৈ ইয়াক যমুনা নামেৰে "
            "জনা যায়। এই ক্ৰমটো লিখি ৰাখক — চাংপো, দিহাং, ব্ৰহ্মপুত্ৰ, যমুনা।"
        ),
    },
    {
        "id": "b05_islands",
        "kind": "islands",
        "narration": (
            "তৃতীয় ফান্দ — মাজুলী আৰু উমানন্দ। বহুতে খৰখেদাত প্ৰশ্নটো ভালকৈ নপঢ়ে। যদি সোধে বিশ্বৰ অন্যতম "
            "বৃহৎ নদীদ্বীপ — উত্তৰ হ'ব মাজুলী। মাজুলী অসমৰ সত্ৰীয়া সংস্কৃতিৰ প্ৰাণকেন্দ্ৰ, আৰু ২০১৬ চনত ইয়াক "
            "জিলা হিচাপে ঘোষণা কৰা হৈছিল। কিন্তু যদি এটা শব্দ সলনি কৰি সোধে বিশ্বৰ ক্ষুদ্ৰতম জনবসতিপূৰ্ণ "
            "নদীদ্বীপ — তেতিয়া উত্তৰ হ'ব গুৱাহাটীৰ উমানন্দ দ্বীপ, যাক পিকক আইলেণ্ড বুলিও কোৱা হয়। ইয়াত বিখ্যাত "
            "উমানন্দ শিৱ মন্দিৰ আছে। মনত ৰাখিব: বৃহৎ মানে মাজুলী, ক্ষুদ্ৰতম মানে উমানন্দ।"
        ),
    },
    {
        "id": "b06_tributaries",
        "kind": "tributaries",
        "narration": (
            "চতুৰ্থ ফান্দ — উত্তৰ পাৰ আৰু দক্ষিণ পাৰৰ উপনৈ। প্ৰথমতে এটা সহজ তথ্য: ব্ৰহ্মপুত্ৰৰ সৰ্ববৃহৎ উপনৈ হ'ল "
            "সোৱণশিৰি। ই উত্তৰ পাৰৰ পৰা আহি মিলিত হৈছে, আৰু ইয়াক সোণৰ নদী বুলিও কোৱা হয়। এতিয়া পৰীক্ষাৰ "
            "ফান্দটো চাওক। অপচনত মানাহ, জীয়া ভৰলী, সোৱণশিৰি আৰু কপিলী একেলগে দি সুধিব — কোনখন দক্ষিণ পাৰৰ "
            "উপনৈ? মনত ৰাখিব: মানাহ, জীয়া ভৰলী আৰু সোৱণশিৰি — এই আটাইকেইখন উত্তৰ পাৰৰ উপনৈ। আনহাতে কপিলী হ'ল "
            "ব্ৰহ্মপুত্ৰৰ দক্ষিণ পাৰৰ অন্যতম প্ৰধান উপনৈ। এই এটা পাৰ্থক্যই বহুতৰ নম্বৰ বচায়।"
        ),
    },
    {
        "id": "b07_city_nw2",
        "kind": "city_nw2",
        "narration": (
            "পঞ্চম ফান্দত দুটা চমু প্ৰশ্ন একেলগে মনত ৰাখক। প্ৰথম — যদি সোধে তলৰ কোনখন চহৰ ব্ৰহ্মপুত্ৰৰ পাৰত "
            "অৱস্থিত নহয়? ডিব্ৰুগড়, তেজপুৰ আৰু গুৱাহাটী ব্ৰহ্মপুত্ৰৰ পাৰত আছে, কিন্তু শিলচৰ চহৰখন বৰাক নদীৰ "
            "পাৰত অৱস্থিত। দ্বিতীয় — ৰাষ্ট্ৰীয় জলপথ! ভাৰতৰ ৰাষ্ট্ৰীয় জলপথ ১ নহয়, ৰাষ্ট্ৰীয় জলপথ ২ ব্ৰহ্মপুত্ৰ "
            "নদীৰ ওপৰত অৱস্থিত। শদিয়াৰ পৰা ধুবুৰীলৈকে ৮৯১ কিলোমিটাৰ অংশটোকে ৰাষ্ট্ৰীয় জলপথ ২ হিচাপে ঘোষণা "
            "কৰা হৈছে।"
        ),
    },
    {
        "id": "b08_cheatsheet",
        "kind": "cheatsheet",
        "narration": (
            "এইখিনিয়েই সেই ৫টা মূল ফান্দ একেলগে: এক — পথ দলং ভূপেন হাজৰিকা, লোহিত নদী, ৰে'ল-কাম-পথ বগীবিল, "
            "প্ৰথম শৰাইঘাট। দুই — চাংপো, নামচা বাৰৱা ইউ-টাৰ্ণ, চিয়াং দিহাং, ব্ৰহ্মপুত্ৰ, যমুনা। তিনি — বৃহৎ মাজুলী, "
            "ক্ষুদ্ৰতম উমানন্দ। চাৰি — সৰ্ববৃহৎ সোৱণশিৰি উত্তৰ পাৰ, দক্ষিণ পাৰৰ কপিলী। পাঁচ — শিলচৰ বৰাক নদীৰ পাৰত, "
            "আৰু ব্ৰহ্মপুত্ৰত ৰাষ্ট্ৰীয় জলপথ ২। এতিয়াই স্ক্ৰীনটো পজ কৰি এটা স্ক্ৰীনশ্বট লৈ ৰাখক — পৰীক্ষাৰ আগৰ "
            "দিনা এই এখন ফটোৱেই যথেষ্ট হ'ব।"
        ),
    },
    {
        "id": "b09_close",
        "kind": "close",
        "narration": (
            "শেষত এটা সৰু প্ৰশ্ন — এই ৫টা ফান্দৰ ভিতৰত আগতে কোনটো নম্বৰত আপুনি আটাইতকৈ বেছি ভুল কৰিছিল? "
            "তলৰ কমেণ্টত কেৱল ১ৰ পৰা ৫ৰ ভিতৰত এটা সংখ্যা লিখি জনাওক।"
        ),
    },
]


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


def ease_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def lerp(a: tuple[float, float], b: tuple[float, float], t: float) -> tuple[float, float]:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def make_sunset_bg(src: Path) -> Image.Image:
    img = Image.open(src).convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    ov = Image.new("RGBA", (WIDTH, HEIGHT), (8, 18, 34, 130))
    return Image.alpha_composite(img, ov).convert("RGB")


def make_navy_bg() -> Image.Image:
    y = np.linspace(0.0, 1.0, HEIGHT, dtype=np.float32)[:, None]
    r = (NAVY_DARK[0] + (TEAL_DEEP[0] - NAVY_DARK[0]) * y * 0.65).astype(np.uint8)
    g = (NAVY_DARK[1] + (TEAL_DEEP[1] - NAVY_DARK[1]) * y * 0.65).astype(np.uint8)
    b = (NAVY_DARK[2] + (NAVY_MID[2] - NAVY_DARK[2]) * y).astype(np.uint8)
    arr = np.repeat(np.stack([r, g, b], axis=2), WIDTH, axis=1)
    img = Image.fromarray(arr)
    d = ImageDraw.Draw(img, "RGBA")
    for gx in range(0, WIDTH, 96):
        d.line([(gx, 0), (gx, HEIGHT)], fill=(255, 255, 255, 13), width=1)
    for gy in range(0, HEIGHT, 96):
        d.line([(0, gy), (WIDTH, gy)], fill=(255, 255, 255, 13), width=1)
    return img


def make_gamosa_bg(src: Path) -> Image.Image:
    img = Image.open(src).convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    # Soft warm-dark wash so infographic colors pop cleanly inside the bamboo-Gamosa border
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([156, 118, WIDTH - 156, HEIGHT - 118], radius=24, fill=(11, 24, 44, 240))
    return img.convert("RGB")


# Polyline describing the Brahmaputra course (stylized Vox-style editorial map coordinates)
MAP_PTS: list[tuple[float, float]] = [
    (270, 390),   # 0: Chemayungdung Glacier, Tibet
    (480, 370),   # 1: Yarlung Tsangpo flowing east
    (730, 350),   # 2: East Tibet
    (1020, 335),  # 3: Approaching Namcha Barwa
    (1285, 325),  # 4: Namcha Barwa peak U-turn!
    (1330, 410),  # 5: Sharp bend down into Arunachal
    (1225, 485),  # 6: Siang / Dihang
    (1080, 520),  # 7: Entering Assam near Sadiya (Dibang + Lohit join)
    (890, 565),   # 8: Upper Assam (Dibrugarh / Majuli)
    (680, 610),   # 9: Middle Assam (Tezpur / Guwahati)
    (495, 645),   # 10: Dhubri (Assam exit)
    (465, 760),   # 11: Bangladesh — meets Teesta
    (520, 880),   # 12: Jamuna flowing south
]


def draw_polyline_partial(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    frac: float,
    color: tuple[int, int, int, int],
    width: int,
) -> tuple[float, float]:
    segs = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    total = sum(segs)
    target = max(0.0, min(1.0, frac)) * total
    acc = 0.0
    out = [pts[0]]
    head = pts[0]
    for i, slen in enumerate(segs):
        if acc + slen <= target:
            out.append(pts[i + 1])
            head = pts[i + 1]
            acc += slen
        else:
            rem = (target - acc) / max(1e-6, slen)
            head = lerp(pts[i], pts[i + 1], rem)
            out.append(head)
            break
    if len(out) >= 2:
        draw.line(out, fill=color, width=width, joint="curve")
    return head


def draw_beat_frame(
    kind: str,
    bgs: dict[str, Image.Image],
    lt: float,
    dur: float,
    gt: float,
    total_dur: float,
) -> np.ndarray:
    if kind in ("hook", "close"):
        img = bgs["sunset"].copy()
    elif kind == "turn":
        img = bgs["gamosa"].copy()
    else:
        img = bgs["navy"].copy()
    d = ImageDraw.Draw(img, "RGBA")

    if kind == "hook":
        a = ease_out(lt / 0.7)
        # Split duel cards
        d.rounded_rectangle(
            [170, 320, 890, 740], radius=28, fill=(14, 28, 52, int(230 * a)), outline=(*CYAN, 255), width=5
        )
        d.rounded_rectangle(
            [1030, 320, 1750, 740], radius=28, fill=(14, 28, 52, int(230 * a)), outline=(*AMBER, 255), width=5
        )
        # VS circle pulsing
        pulse = int(62 + 6 * math.sin(gt * 5.0))
        d.ellipse([960 - pulse, 530 - pulse, 960 + pulse, 530 + pulse], fill=(*CRIMSON, 255), outline=(*AMBER_LIGHT, 255), width=5)
        # Question bottom banner
        d.rounded_rectangle([390, 800, 1530, 915], radius=24, fill=(*CRIMSON, 240), outline=(*AMBER, 255), width=4)

    elif kind == "turn":
        # 5 animated numbered rows inside bamboo-Gamosa navy card
        ys = [305, 425, 545, 665, 785]
        colors = [AMBER, CYAN, EMERALD, (168, 85, 247), RED_X]
        for idx, (yy, col) in enumerate(zip(ys, colors, strict=True)):
            prog = ease_out((lt - idx * 0.45) / 0.55)
            if prog <= 0:
                continue
            dx = int((1.0 - prog) * -90)
            x1, x2 = 240 + dx, 1680 + dx
            d.rounded_rectangle([x1, yy, x2, yy + 94], radius=18, fill=(24, 42, 74, int(240 * prog)), outline=(*col, int(240 * prog)), width=4)
            d.ellipse([x1 + 22, yy + 15, x1 + 86, yy + 79], fill=(*col, int(255 * prog)))

    elif kind == "bridges":
        # Animated horizontal comparison bars for Bhupen Hazarika (9.15 km) & Bogibeel (4.94 km)
        max_bar = 1020
        p1 = ease_out((lt - 0.6) / 1.4)
        p2 = ease_out((lt - 4.0) / 1.4)
        p3 = ease_out((lt - 8.0) / 1.0)
        rows = [
            (315, p1, 1.0, AMBER),
            (545, p2, 4.94 / 9.15, CYAN),
            (775, p3, 0.36, EMERALD),
        ]
        for yy, prog, ratio, col in rows:
            d.rounded_rectangle([170, yy, 1750, yy + 165], radius=22, fill=(18, 36, 66, 238), outline=(*col, 210), width=3)
            # Track
            d.rounded_rectangle([605, yy + 74, 605 + max_bar, yy + 122], radius=16, fill=(255, 255, 255, 28))
            bw = int(max_bar * ratio * prog)
            if bw > 20:
                d.rounded_rectangle([605, yy + 74, 605 + bw, yy + 122], radius=16, fill=(*col, 240))

    elif kind == "map":
        # Stylized Vox-style land & water zone card
        d.rounded_rectangle([160, 225, 1760, 930], radius=26, fill=(16, 40, 58, 245), outline=(*AMBER, 200), width=4)
        # Subtle topographic elevation rings around Tibet plateau & Namcha Barwa
        for rad in (120, 210, 300):
            d.ellipse([1285 - rad, 325 - rad * 0.55, 1285 + rad, 325 + rad * 0.55], outline=(255, 255, 255, 20), width=2)
        for rad in (180, 310):
            d.ellipse([480 - rad, 370 - rad * 0.45, 480 + rad, 370 + rad * 0.45], outline=(255, 255, 255, 18), width=2)
        # Region divider hints (horizontal subtle dashed borders)
        d.line([(180, 445), (1740, 445)], fill=(255, 255, 255, 36), width=2)
        d.line([(180, 665), (1740, 665)], fill=(255, 255, 255, 36), width=2)
        # Draw base faint river route
        d.line(MAP_PTS, fill=(56, 189, 248, 45), width=16, joint="curve")
        # Progressive animated bright river path!
        draw_frac = ease_out(min(1.0, lt / max(1.0, dur * 0.72)))
        draw_polyline_partial(d, MAP_PTS, draw_frac, (*CYAN, 110), 28)
        head = draw_polyline_partial(d, MAP_PTS, draw_frac, (*AMBER_LIGHT, 255), 11)
        # Pulsing head beacon
        pr = int(16 + 6 * math.sin(gt * 6.0))
        d.ellipse([head[0] - pr, head[1] - pr, head[0] + pr, head[1] + pr], fill=(*AMBER, 130), outline=(*WHITE, 255), width=3)
        # Fixed milestone pins (appear as line reaches them)
        pins = [
            (0.02, MAP_PTS[0], WHITE),
            (0.36, MAP_PTS[4], RED_X),
            (0.56, MAP_PTS[6], EMERALD),
            (0.70, MAP_PTS[8], AMBER),
            (0.88, MAP_PTS[10], CYAN),
            (0.96, MAP_PTS[12], (168, 85, 247)),
        ]
        for thr, (px, py), col in pins:
            if draw_frac >= thr:
                d.ellipse([px - 15, py - 15, px + 15, py + 15], fill=(*col, 255), outline=(*NAVY_DARK, 255), width=4)

    elif kind == "islands":
        # Left card: Majuli (LARGE river island), Right card: Umananda (SMALLEST inhabited)
        d.rounded_rectangle([150, 245, 920, 910], radius=28, fill=(14, 52, 60, 240), outline=(*EMERALD, 245), width=5)
        d.rounded_rectangle([1000, 245, 1770, 910], radius=28, fill=(24, 34, 62, 240), outline=(*AMBER, 245), width=5)
        p_maj = ease_out(min(1.0, lt / 1.2))
        p_uma = ease_out(min(1.0, max(0.0, (lt - 2.2) / 1.0)))
        # River water rings + organic island scale
        r_m = int(175 * p_maj)
        if r_m > 10:
            d.ellipse([535 - r_m - 30, 560 - r_m * 0.62 - 20, 535 + r_m + 30, 560 + r_m * 0.62 + 20], fill=(*CYAN, 65), outline=(*CYAN, 160), width=4)
            d.ellipse([535 - r_m, 560 - r_m * 0.62, 535 + r_m, 560 + r_m * 0.62], fill=(*EMERALD, 210), outline=(*WHITE, 230), width=5)
        r_u = int(56 * p_uma)
        if r_u > 8:
            d.ellipse([1385 - r_u - 68, 560 - r_u - 34, 1385 + r_u + 68, 560 + r_u + 34], fill=(*CYAN, 65), outline=(*CYAN, 160), width=4)
            d.ellipse([1385 - r_u, 560 - r_u * 0.85, 1385 + r_u, 560 + r_u * 0.85], fill=(*AMBER, 235), outline=(*WHITE, 230), width=5)

    elif kind == "tributaries":
        # Central Brahmaputra channel flowing west (right -> left visually or left -> right)
        d.rounded_rectangle([140, 230, 1780, 930], radius=26, fill=(14, 34, 58, 240), outline=(*CYAN, 180), width=3)
        # Main river horizontal band
        d.rounded_rectangle([200, 540, 1720, 625], radius=36, fill=(*CYAN, 175), outline=(*WHITE, 190), width=4)
        # Flowing wave stripes inside main river
        shift = int((gt * 90) % 140)
        for wx in range(230 - shift, 1700, 140):
            if wx >= 210 and wx + 65 <= 1710:
                d.line([(wx, 582), (wx + 65, 582)], fill=(*WHITE, 130), width=5)
        # North Bank tributary arrows (3 down arrows into main river)
        north_xs = [490, 960, 1430]
        for idx, nx in enumerate(north_xs):
            prog = ease_out(min(1.0, max(0.0, (lt - idx * 0.45) / 0.85)))
            y_end = int(365 + (540 - 365) * prog)
            col = EMERALD if idx == 0 else CYAN
            w = 18 if idx == 0 else 12
            d.line([(nx, 365), (nx, y_end)], fill=(*col, 245), width=w)
            if prog > 0.7:
                d.polygon([(nx - 26, y_end - 22), (nx + 26, y_end - 22), (nx, y_end + 10)], fill=(*col, 255))
            d.rounded_rectangle([nx - 170, 280, nx + 170, 355], radius=16, fill=(*col, 48), outline=(*col, 240), width=3)
        # South Bank highlighted arrow (Kopili!)
        sp = ease_out(min(1.0, max(0.0, (lt - 2.0) / 1.0)))
        if sp > 0:
            y_end = int(800 - (800 - 625) * sp)
            d.line([(960, 800), (960, y_end)], fill=(*AMBER, 255), width=20)
            if sp > 0.7:
                d.polygon([(930, y_end + 22), (990, y_end + 22), (960, y_end - 12)], fill=(*AMBER, 255))
            d.rounded_rectangle([650, 806, 1270, 898], radius=20, fill=(*AMBER, 55), outline=(*AMBER, 255), width=5)

    elif kind == "city_nw2":
        # Top half: City comparison (3 green checks vs 1 red X Silchar)
        d.rounded_rectangle([150, 240, 1770, 560], radius=24, fill=(16, 36, 62, 240), outline=(*CYAN, 180), width=3)
        xs = [215, 595, 975, 1355]
        for idx, xx in enumerate(xs):
            is_trap = idx == 3
            col = RED_X if is_trap else EMERALD
            d.rounded_rectangle([xx, 345, xx + 335, 495], radius=20, fill=(*col, 52), outline=(*col, 250), width=5)
        # Bottom half: National Waterway 2 route bar (Sadiya <-> Dhubri 891 km)
        d.rounded_rectangle([150, 600, 1770, 920], radius=24, fill=(16, 36, 62, 240), outline=(*AMBER, 240), width=4)
        np_bar = ease_out(min(1.0, max(0.0, (lt - 2.0) / 1.8)))
        d.line([(360, 775), (1560, 775)], fill=(255, 255, 255, 45), width=14)
        ex = int(360 + (1560 - 360) * np_bar)
        d.line([(360, 775), (ex, 775)], fill=(*AMBER, 255), width=14)
        d.ellipse([334, 749, 386, 801], fill=(*EMERALD, 255), outline=(*WHITE, 255), width=4)
        d.ellipse([1534, 749, 1586, 801], fill=(*CYAN, 255), outline=(*WHITE, 255), width=4)

    elif kind == "cheatsheet":
        # Clean screenshot-ready 5-row summary card
        d.rounded_rectangle([135, 215, 1785, 955], radius=28, fill=(12, 26, 48, 250), outline=(*AMBER, 250), width=5)
        cols = [AMBER, CYAN, EMERALD, (168, 85, 247), RED_X]
        for idx, col in enumerate(cols):
            yy = 265 + idx * 130
            d.rounded_rectangle([185, yy, 1735, yy + 106], radius=16, fill=(24, 44, 76, 245), outline=(*col, 220), width=3)
            d.ellipse([212, yy + 22, 274, yy + 84], fill=(*col, 255))

    elif kind == "close":
        d.rounded_rectangle([240, 265, 1680, 815], radius=34, fill=(10, 22, 42, 205), outline=(*AMBER, 255), width=5)
        pulse = int(4 + 3 * math.sin(gt * 4.5))
        d.rounded_rectangle([420 - pulse, 635 - pulse, 1500 + pulse, 745 + pulse], radius=28, fill=(*EMERALD, 235), outline=(*WHITE, 235), width=4)

    # Bottom progress bar
    bw = int(WIDTH * max(0.0, min(1.0, gt / max(0.1, total_dur))))
    d.rectangle([0, HEIGHT - 12, WIDTH, HEIGHT], fill=(255, 255, 255, 35))
    d.rectangle([0, HEIGHT - 12, bw, HEIGHT], fill=(*AMBER, 255))
    return np.asarray(img, dtype=np.uint8)


def fmt_ass(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def write_ass(timings: list[tuple[dict[str, str], float, float]], out_path: Path) -> None:
    total_end = fmt_ass(timings[-1][2])
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {WIDTH}\n"
        f"PlayResY: {HEIGHT}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: D,{FONT_AS},42,&H00FFFFFF,&H00FFFFFF,&H00000000,&H88000000,"
        "-1,0,0,0,100,100,0,0,1,3,1,5,40,40,0,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    ev: list[str] = [
        f"Dialogue: 0,0:00:00.00,{total_end},D,,0,0,0,,"
        r"{\an9\pos(1870,34)\fs28\b1\c&H0049D3FC&}ADRE 3.0 • Assam Police • APSC"
    ]

    def add(t0: float, t1: float, x: int, y: int, fs: int, col: str, txt: str, extra: str = "") -> None:
        ev.append(
            f"Dialogue: 0,{fmt_ass(t0)},{fmt_ass(t1)},D,,0,0,0,,"
            f"{{\\pos({x},{y})\\fs{fs}\\b1\\c{col}{extra}}}{txt}"
        )

    for b, t0, t1 in timings:
        k = b["kind"]
        if k == "hook":
            add(t0, t1, 960, 175, 42, "&H000B9EF5&", "অসম সাধাৰণ জ্ঞান • পৰীক্ষাৰ সতৰ্কবাণী")
            add(t0, t1, 530, 425, 48, "&H00F8BD38&", "বগীবিল দলং")
            add(t0, t1, 530, 525, 68, "&H00FFFFFF&", "4.94 কি.মি.")
            add(t0, t1, 530, 625, 34, "&H00CBD5E1&", "ৰে'ল-কাম-পথ দলং • ২০১৮")
            add(t0, t1, 1390, 425, 44, "&H000B9EF5&", "ড° ভূপেন হাজৰিকা সেতু")
            add(t0, t1, 1390, 525, 68, "&H00FFFFFF&", "9.15 কি.মি.")
            add(t0, t1, 1390, 625, 34, "&H00CBD5E1&", "পথ দলং • লোহিত নদী")
            add(t0, t1, 960, 530, 46, "&H00FFFFFF&", "VS")
            add(t0, t1, 960, 858, 52, "&H00FFFFFF&", "কোনখন দলং দীঘল? উত্তৰ জানেনে?")

        elif k == "turn":
            add(t0, t1, 960, 200, 62, "&H0049D3FC&", "ব্ৰহ্মপুত্ৰ নদীৰ ৫টা পৰীক্ষাৰ ফান্দ", r"\fad(200,150)")
            items = [
                ("১", "দলং ৩খন: ভূপেন হাজৰিকা • বগীবিল • শৰাইঘাট"),
                ("২", "একেখন নদী, ৪টা নাম আৰু নামচা বাৰৱা ইউ-টাৰ্ণ"),
                ("৩", "মাজুলী (বৃহৎ) বনাম উমানন্দ (ক্ষুদ্ৰতম)"),
                ("৪", "উত্তৰ পাৰ (সোৱণশিৰি) বনাম দক্ষিণ পাৰ (কপিলী)"),
                ("৫", "শিলচৰ (বৰাক নদী) আৰু ৰাষ্ট্ৰীয় জলপথ ২"),
            ]
            for idx, (num, label) in enumerate(items):
                ts = t0 + idx * 0.45
                yy = 352 + idx * 120
                add(ts, t1, 294, yy, 42, "&H00FFFFFF&", num, r"\bord0\shad0")
                ev.append(
                    f"Dialogue: 0,{fmt_ass(ts)},{fmt_ass(t1)},D,,0,0,0,,"
                    f"{{\\an4\\pos(365,{yy})\\fs40\\b1\\c&H00FFFFFF&\\fad(180,100)}}{label}"
                )

        elif k == "bridges":
            add(t0, t1, 960, 155, 64, "&H000B9EF5&", "ফান্দ ১: তিনিখন বিখ্যাত দলং")
            add(t0, t1, 960, 240, 34, "&H00E2E8F0&", "পথ দলং নে ৰে'ল-কাম-পথ — প্ৰশ্নটো ভালকৈ পঢ়িব")
            # Row 1
            ev.append(f"Dialogue: 0,{fmt_ass(t0+0.3)},{fmt_ass(t1)},D,,0,0,0,,{{\\an4\\pos(205,375)\\fs38\\b1\\c&H0049D3FC&}}ভূপেন হাজৰিকা সেতু")
            ev.append(f"Dialogue: 0,{fmt_ass(t0+0.3)},{fmt_ass(t1)},D,,0,0,0,,{{\\an4\\pos(205,432)\\fs25\\c&H00CBD5E1&}}দীৰ্ঘতম পথ দলং • লোহিত নদী")
            add(t0 + 1.0, t1, 1650, 360, 42, "&H00FFFFFF&", "9.15 কি.মি.")
            # Row 2
            ev.append(f"Dialogue: 0,{fmt_ass(t0+3.8)},{fmt_ass(t1)},D,,0,0,0,,{{\\an4\\pos(205,605)\\fs38\\b1\\c&H00F8BD38&}}বগীবিল দলং (২০১৮)")
            ev.append(f"Dialogue: 0,{fmt_ass(t0+3.8)},{fmt_ass(t1)},D,,0,0,0,,{{\\an4\\pos(205,662)\\fs24\\c&H00CBD5E1&}}দীৰ্ঘতম ৰে'ল-কাম-পথ • ডিব্ৰুগড়–ধেমাজি")
            add(t0 + 4.4, t1, 1280, 590, 42, "&H00FFFFFF&", "4.94 কি.মি.")
            # Row 3
            ev.append(f"Dialogue: 0,{fmt_ass(t0+7.8)},{fmt_ass(t1)},D,,0,0,0,,{{\\an4\\pos(205,835)\\fs38\\b1\\c&H0081B910&}}শৰাইঘাট দলং (১৯৬২)")
            ev.append(f"Dialogue: 0,{fmt_ass(t0+7.8)},{fmt_ass(t1)},D,,0,0,0,,{{\\an4\\pos(205,892)\\fs25\\c&H00CBD5E1&}}প্ৰথম ৰে'ল-কাম-পথ দলং • গুৱাহাটী")
            add(t0 + 8.3, t1, 1140, 820, 38, "&H00FFFFFF&", "প্ৰথমখন!")

        elif k == "map":
            add(t0, t1, 960, 125, 62, "&H000B9EF5&", "ফান্দ ২: একেখন নদী, ৪টা নাম!")
            add(t0, t1, 960, 188, 32, "&H00E2E8F0&", "মুঠ: ~২,৯০০ কি.মি.  •  ভাৰত: ~৯১৬ কি.মি.  •  অসম: ~৭২০ কি.মি.")
            add(t0 + 1.0, t1, 470, 305, 36, "&H00FFFFFF&", "১. য়াৰ্লুং চাংপো (তিব্বত)")
            add(t0 + 2.0, t1, 310, 435, 24, "&H00CBD5E1&", "চেমায়ুংডুং হিমবাহ")
            add(t0 + 7.5, t1, 1465, 285, 34, "&H006CE5FF&", "নামচা বাৰৱা U-Turn!")
            add(t0 + 12.0, t1, 1465, 495, 36, "&H0081B910&", "২. চিয়াং / দিহাং (অৰুণাচল)")
            add(t0 + 17.0, t1, 950, 625, 42, "&H000B9EF5&", "৩. ব্ৰহ্মপুত্ৰ (অসম)")
            add(t0 + 23.0, t1, 330, 650, 28, "&H00F8BD38&", "ধুবুৰী")
            add(t0 + 25.0, t1, 820, 865, 40, "&H00F755A8&", "৪. যমুনা (বাংলাদেশ • তিস্তাৰ লগত)")
            add(t0 + 28.0, t1, 1340, 860, 32, "&H0049D3FC&", "ক্ৰম: চাংপো → দিহাং → ব্ৰহ্মপুত্ৰ → যমুনা")

        elif k == "islands":
            add(t0, t1, 960, 140, 64, "&H000B9EF5&", "ফান্দ ৩: মাজুলী বনাম উমানন্দ")
            add(t0, t1, 960, 205, 32, "&H00E2E8F0&", "এটা শব্দ সলনি হ'লেই উত্তৰ সলনি হয়!")
            add(t0, t1, 535, 325, 58, "&H0081B910&", "মাজুলী")
            add(t0, t1, 535, 560, 38, "&H00FFFFFF&", "সত্ৰীয়া সংস্কৃতি", r"\bord0\shad1")
            add(t0, t1, 535, 775, 36, "&H00FFFFFF&", "বিশ্বৰ অন্যতম বৃহৎ নদীদ্বীপ")
            add(t0, t1, 535, 838, 32, "&H00A7F3D0&", "২০১৬ চনত জিলা ঘোষণা")
            add(t0, t1, 1385, 325, 58, "&H000B9EF5&", "উমানন্দ")
            add(t0, t1, 1385, 560, 28, "&H000F172A&", "পিকক", r"\bord0\shad0")
            add(t0, t1, 1385, 775, 34, "&H00FFFFFF&", "ক্ষুদ্ৰতম জনবসতিপূৰ্ণ নদীদ্বীপ")
            add(t0, t1, 1385, 838, 32, "&H0049D3FC&", "গুৱাহাটী • শিৱ মন্দিৰ")

        elif k == "tributaries":
            add(t0, t1, 960, 135, 62, "&H000B9EF5&", "ফান্দ ৪: উত্তৰ পাৰ বনাম দক্ষিণ পাৰ")
            add(t0, t1, 960, 196, 32, "&H00E2E8F0&", "প্ৰধান উপনৈসমূহ মনত ৰাখক")
            add(t0, t1, 490, 318, 34, "&H0081B910&", "সোৱণশিৰি (সৰ্ববৃহৎ)")
            add(t0, t1, 960, 318, 34, "&H00F8BD38&", "মানাহ (উত্তৰ পাৰ)")
            add(t0, t1, 1430, 318, 34, "&H00F8BD38&", "জীয়া ভৰলী (উত্তৰ পাৰ)")
            add(t0, t1, 960, 582, 42, "&H000F172A&", "←  মূল ব্ৰহ্মপুত্ৰ নদী  ←", r"\bord0\shad0")
            add(t0 + 2.0, t1, 960, 852, 40, "&H00FFFFFF&", "দক্ষিণ পাৰ: কপিলী নদী  ★")

        elif k == "city_nw2":
            add(t0, t1, 960, 135, 62, "&H000B9EF5&", "ফান্দ ৫: চহৰ আৰু ৰাষ্ট্ৰীয় জলপথ")
            add(t0, t1, 960, 290, 38, "&H00FFFFFF&", "কোনখন চহৰ ব্ৰহ্মপুত্ৰৰ পাৰত অৱস্থিত নহয়?")
            add(t0, t1, 382, 405, 42, "&H00FFFFFF&", "ডিব্ৰুগড়  ✓")
            add(t0, t1, 762, 405, 42, "&H00FFFFFF&", "তেজপুৰ  ✓")
            add(t0, t1, 1142, 405, 42, "&H00FFFFFF&", "গুৱাহাটী  ✓")
            add(t0, t1, 1522, 395, 44, "&H00FFFFFF&", "শিলচৰ  ✗")
            add(t0, t1, 1522, 452, 26, "&H00FECACA&", "(বৰাক নদী!)")
            add(t0 + 1.5, t1, 960, 665, 44, "&H0049D3FC&", "ৰাষ্ট্ৰীয় জলপথ ২ (National Waterway-2)")
            add(t0 + 2.0, t1, 360, 845, 36, "&H0081B910&", "শদিয়া")
            add(t0 + 2.0, t1, 960, 845, 40, "&H00FFFFFF&", "891 কি.মি.  •  NW-1 নহয়!")
            add(t0 + 2.0, t1, 1560, 845, 36, "&H00F8BD38&", "ধুবুৰী")

        elif k == "cheatsheet":
            add(t0, t1, 960, 128, 60, "&H0049D3FC&", "এক স্ক্ৰীনত ৫টা ফান্দ — স্ক্ৰীনশ্বট লওক!")
            rows = [
                ("১", "দলং: পথ = ভূপেন হাজৰিকা (লোহিত)  |  ৰে'ল-পথ = বগীবিল  |  প্ৰথম = শৰাইঘাট"),
                ("২", "নাম: চাংপো → নামচা বাৰৱা U-Turn → চিয়াং/দিহাং → ব্ৰহ্মপুত্ৰ → যমুনা"),
                ("৩", "নদীদ্বীপ: বৃহৎ = মাজুলী (২০১৬ জিলা)  |  ক্ষুদ্ৰতম জনবসতিপূৰ্ণ = উমানন্দ"),
                ("৪", "উপনৈ: সৰ্ববৃহৎ উত্তৰ পাৰ = সোৱণশিৰি  |  দক্ষিণ পাৰ = কপিলী"),
                ("৫", "চহৰ/জলপথ: শিলচৰ = বৰাক নদী  |  ব্ৰহ্মপুত্ৰ = NW-2 (891 কি.মি.)"),
            ]
            for idx, (num, text) in enumerate(rows):
                yy = 318 + idx * 130
                add(t0, t1, 243, yy, 38, "&H00FFFFFF&", num, r"\bord0\shad0")
                ev.append(
                    f"Dialogue: 0,{fmt_ass(t0)},{fmt_ass(t1)},D,,0,0,0,,"
                    f"{{\\an4\\pos(305,{yy})\\fs33\\b1\\c&H00FFFFFF&}}{text}"
                )

        elif k == "close":
            add(t0, t1, 960, 395, 72, "&H0049D3FC&", "এটা সৰু প্ৰশ্ন!")
            add(t0, t1, 960, 525, 44, "&H00FFFFFF&", "এই ৫টাৰ ভিতৰত কোনটোত আগতে ভুল কৰিছিল?")
            add(t0, t1, 960, 690, 48, "&H00FFFFFF&", "কমেণ্টত ১–৫ লিখি জনাওক!", r"\bord0\shad1")

    out_path.write_text(header + "\n".join(ev) + "\n", encoding="utf-8")


def synth_ambient_bgm(out_wav: Path, duration_s: float = 18.0) -> None:
    """Warm, soft copyright-free ambient drone/chord bed suitable for Assamese GK narration."""
    chords = [
        [220.00, 277.18, 329.63],
        [196.00, 246.94, 293.66],
        [174.61, 220.00, 261.63],
        [196.00, 246.94, 329.63],
    ]
    n = int(duration_s * SR)
    t = np.arange(n, dtype=np.float32) / SR
    seg = duration_s / len(chords)
    audio = np.zeros(n, dtype=np.float32)
    for idx, freqs in enumerate(chords):
        mask = (t >= idx * seg) & (t < (idx + 1) * seg)
        lt = t[mask] - idx * seg
        env = np.sin(np.pi * lt / seg) ** 0.75
        pad = sum(np.sin(2 * np.pi * f * lt) * 0.13 for f in freqs)
        audio[mask] = pad * env
    # Subtle soft low drone (tanpura-inspired warmth)
    audio += np.sin(2 * np.pi * 110.0 * t) * 0.04
    right = np.roll(audio, 420)
    stereo = np.clip(np.stack([audio, right], axis=1), -0.95, 0.95)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((stereo * 32767).astype(np.int16).tobytes())


def master_audio(voice_wav: Path, bgm_wav: Path, out_wav: Path, dur: float) -> dict[str, str]:
    pre = out_wav.with_suffix(".pre.wav")
    fade_st = max(0.0, dur - 2.0)
    fc = (
        f"[1:a]atrim=0:{dur:.3f},afade=t=in:st=0:d=1.2,"
        f"afade=t=out:st={fade_st:.3f}:d=2.0,volume=0.20[bgm];"
        "[0:a]asplit=2[vs][vm];"
        "[bgm][vs]sidechaincompress=threshold=0.03:ratio=7:attack=35:release=380[dk];"
        "[vm][dk]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[mix]"
    )
    run_cmd(
        [
            "ffmpeg", "-y", "-i", str(voice_wav), "-stream_loop", "-1", "-i", str(bgm_wav),
            "-filter_complex", fc, "-map", "[mix]", "-t", f"{dur:.3f}",
            "-ar", str(SR), "-ac", "2", str(pre),
        ]
    )
    p1 = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(pre), "-af",
         "loudnorm=I=-14:TP=-1.0:LRA=7:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    stats = json.loads(re.search(r"\{\s*\"input_i\".*?\}", p1.stderr, re.S).group(0))
    ln = (
        f"loudnorm=I=-14:TP=-1.0:LRA=7:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true"
    )
    run_cmd(["ffmpeg", "-y", "-i", str(pre), "-af", ln, "-ar", str(SR), "-ac", "2", str(out_wav)])
    pre.unlink(missing_ok=True)
    pv = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(out_wav), "-af",
         "loudnorm=I=-14:TP=-1.0:LRA=7:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    mv = re.search(r"\{\s*\"input_i\".*?\}", pv.stderr, re.S)
    return json.loads(mv.group(0)) if mv else {}


def main() -> int:
    work = Path("runs/brahmaputra_5traps_as")
    audio_dir = work / "audio"
    out_dir = work / "outputs"
    audio_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    model_dir = Path("assets/voices/indic-tiny-tts-assamese")
    intro_src = Path("runs/brahmaputra_quiz_as/ui/intro_bg.png")
    frame_src = Path("runs/brahmaputra_quiz_as/ui/quiz_frame.png")

    print("[1/5] Synthesizing native Assamese narration (indic-tiny-tts-assamese)...")
    sys.path.insert(0, str(model_dir.resolve()))
    from indic_tiny_tts import TinyTTSOnnx

    tts = TinyTTSOnnx.from_pretrained(str(model_dir))
    wavs: list[Path] = []
    timings: list[tuple[dict[str, str], float, float]] = []
    cursor = 0.0
    for b in BEATS:
        raw_w = audio_dir / f"{b['id']}_24k.wav"
        std_w = audio_dir / f"{b['id']}.wav"
        if not std_w.exists():
            arr = tts.synthesize(b["narration"], voice="female", seed=0)
            tts.save_wav(arr, str(raw_w))
            run_cmd(
                ["ffmpeg", "-y", "-i", str(raw_w), "-af", "apad=pad_dur=0.55",
                 "-ar", str(SR), "-ac", "1", str(std_w)]
            )
            raw_w.unlink(missing_ok=True)
        d = ffprobe_duration(std_w)
        wavs.append(std_w)
        timings.append((b, cursor, cursor + d))
        print(f"      [{b['id']}] {d:.2f}s")
        cursor += d

    total_dur = cursor
    vo_full = audio_dir / "voice_full.wav"
    ins: list[str] = []
    lbls: list[str] = []
    for i, w in enumerate(wavs):
        ins.extend(["-i", str(w)])
        lbls.append(f"[{i}:a]")
    run_cmd(
        ["ffmpeg", "-y", *ins, "-filter_complex",
         f"{''.join(lbls)}concat=n={len(wavs)}:v=0:a=1[vo]",
         "-map", "[vo]", "-ar", str(SR), "-ac", "1", str(vo_full)]
    )

    print("[2/5] Mixing ambient BGM + ducking + two-pass -14 LUFS master...")
    bgm = audio_dir / "bgm.wav"
    master = audio_dir / "master_14lufs.wav"
    synth_ambient_bgm(bgm)
    vstats = master_audio(vo_full, bgm, master, total_dur)
    print(f"      Verified loudness: I={vstats.get('input_i')} LUFS, TP={vstats.get('input_tp')} dBTP")

    print("[3/5] Writing HarfBuzz Noto Sans Bengali ASS overlays...")
    ass_path = work / "lesson_as.ass"
    write_ass(timings, ass_path)

    print(f"[4/5] Rendering 1080p lesson ({ANIM_FPS}fps editorial -> {OUT_FPS}fps, {total_dur/60:.2f} min)...")
    final_mp4 = out_dir / "brahmaputra_5traps_as_16x9.mp4"
    safe_ass = str(ass_path.resolve()).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    bgs = {
        "sunset": make_sunset_bg(intro_src),
        "navy": make_navy_bg(),
        "gamosa": make_gamosa_bg(frame_src),
    }
    ff = subprocess.Popen(
        [
            "ffmpeg", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(ANIM_FPS),
            "-i", "-", "-i", str(master),
            "-vf", f"fps={OUT_FPS},ass='{safe_ass}',format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            str(final_mp4),
        ],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    assert ff.stdin is not None
    for b, t0, t1 in timings:
        s_dur = max(0.2, t1 - t0)
        n_frames = max(1, int(round(s_dur * ANIM_FPS)))
        for fi in range(n_frames):
            lt = fi / ANIM_FPS
            frame = draw_beat_frame(b["kind"], bgs, lt, s_dur, t0 + lt, total_dur)
            ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    err = ff.stderr.read().decode("utf-8", errors="replace") if ff.stderr else ""
    if ff.wait() != 0:
        raise RuntimeError(f"FFmpeg encode failed:\n{err[-1200:]}")

    size_mb = final_mp4.stat().st_size / (1024 * 1024)
    print(f"[5/5] DONE! {final_mp4} ({ffprobe_duration(final_mp4)/60:.2f} min, {size_mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
