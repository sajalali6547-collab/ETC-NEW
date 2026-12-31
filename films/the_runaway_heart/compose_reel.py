#!/usr/bin/env python3
"""compose_reel.py - Compose 'The Runaway Heart (Pixar Edition)' 1080x1920 @ 24fps (20.00s).

Combines the 6 consistent Pixar-style 3D scenes with:
- Smooth cubic-eased Ken Burns camera moves tailored per beat (cleanly cropped past corner marks)
- 0.65s silky cross-dissolves with subtle warm romantic glow pulse
- Live animated additive bokeh / golden fireflies / floating rose-pink heart motes
- Synced 1.15 Hz heartbeat warm glow shimmer (matching audio/master.wav!)
- Pipes raw RGB24 straight into FFmpeg 7.0.2-static H.264 + AAC -14 LUFS master!
"""
import math
import os
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ART = "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/20f4bfd3-bbe5-4366-bbe6-6db46279f14e"
REF = "/home/antigravity/upload/fdaed65e-c3de-4755-93ea-b26203a5f75c/photo-20261231-113436-q1yifm.png"
AUDIO = "/home/antigravity/projects/runaway_heart_3d/audio/master.wav"
OUT_MP4 = "/home/antigravity/projects/runaway_heart_3d/out/the_runaway_heart_pixar_1080x1920.mp4"
FFMPEG = "/home/antigravity/.local/bin/ffmpeg"

W, H = 1080, 1920
FPS = 24
DUR = 20.0
TOTAL = int(FPS * DUR)  # 480 frames
XFADE = 0.65

# (path, t_start, t_end, (z0, cx0, cy0), (z1, cx1, cy1), pulse_xy_or_None)
# z >= 1.10 safely keeps any bottom-right sparkle outside the crop window!
SCENES = [
    (f"{ART}/scene1_first_glance_1798697328456.jpg",   0.0,  3.7, (1.03, 0.50, 0.48), (1.13, 0.52, 0.44), (0.64, 0.44, (255, 90, 130))),
    (f"{ART}/scene2_floating_heart_1798697326192.jpg", 3.7,  7.2, (1.05, 0.50, 0.49), (1.14, 0.50, 0.42), (0.50, 0.39, (255, 110, 145))),
    (REF,                                              7.2, 10.6, (1.14, 0.47, 0.44), (1.22, 0.48, 0.41), None),
    (f"{ART}/scene4_joyful_twirl_1798697462458.jpg",  10.6, 14.0, (1.04, 0.50, 0.47), (1.14, 0.48, 0.42), (0.44, 0.46, (255, 200, 120))),
    (f"{ART}/scene5_hearts_unite_1798697337661.jpg",  14.0, 17.2, (1.14, 0.49, 0.40), (1.22, 0.49, 0.34), (0.50, 0.17, (255, 120, 140))),
    (f"{ART}/scene6_starry_embrace_1798697342558.jpg",17.2, 20.0, (1.15, 0.50, 0.48), (1.02, 0.50, 0.48), (0.54, 0.46, (255, 195, 130))),
]


def smoothstep(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def load_cover_image(path):
    """Load RGB image resized to exact 9:16 high-res canvas (1350x2400) for crisp zoom crops."""
    im = Image.open(path).convert("RGB")
    tw, th = int(W * 1.32), int(H * 1.32)
    sw, sh = im.size
    scale = max(tw / sw, th / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = (nw - tw) // 2
    y0 = (nh - th) // 2
    return im.crop((x0, y0, x0 + tw, y0 + th))


def crop_ken_burns(src_im, z, cx, cy):
    """Sub-pixel-smooth crop & resize back to 1080x1920."""
    sw, sh = src_im.size
    cw = sw / z
    ch = sh / z
    left = cx * sw - cw * 0.5
    top = cy * sh - ch * 0.5
    # Keep strictly inside bounds
    left = max(0.0, min(sw - cw, left))
    top = max(0.0, min(sh - ch, top))
    return src_im.resize((W, H), Image.Resampling.BILINEAR, box=(left, top, left + cw, top + ch))


def make_vignette():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx / W - 0.5) * 2.0
    ny = (yy / H - 0.5) * 2.0
    r2 = nx * nx * 0.92 + ny * ny * 0.78
    vig = 1.0 - 0.28 * np.clip((r2 - 0.45) / 1.15, 0.0, 1.0) ** 1.4
    return vig[:, :, None]


def make_glow_sprite(size, color):
    """Soft circular radial glow sprite (float32 HxWx3)."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    c = (size - 1) * 0.5
    r = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / max(1.0, c)
    # Bright core + silky Gaussian halo
    core = np.exp(-(r * r) / 0.08) * 0.95
    halo = np.exp(-(r * r) / 0.34) * 0.45
    alpha = np.clip((core + halo) * (r < 1.0), 0.0, 1.0)
    sprite = np.zeros((size, size, 3), dtype=np.float32)
    for k in range(3):
        sprite[:, :, k] = alpha * (color[k] / 255.0)
    return sprite


def make_heart_sprite(size, color):
    """Delicate soft glowing mini heart sprite."""
    im = Image.new("L", (size, size), 0)
    dr = ImageDraw.Draw(im)
    pts = []
    for i in range(64):
        t = (i / 64.0) * 2.0 * math.pi
        hx = 16.0 * (math.sin(t) ** 3)
        hz = 13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t)
        px = size * 0.5 + (hx / 18.0) * size * 0.34
        py = size * 0.52 - (hz / 18.0) * size * 0.34
        pts.append((px, py))
    dr.polygon(pts, fill=255)
    im = im.filter(ImageFilter.GaussianBlur(radius=max(1.0, size * 0.08)))
    a = np.asarray(im, dtype=np.float32) / 255.0
    sprite = np.zeros((size, size, 3), dtype=np.float32)
    for k in range(3):
        sprite[:, :, k] = a * (color[k] / 255.0)
    return sprite


def add_sprite(frame, sprite, cx, cy, gain):
    sh, sw = sprite.shape[:2]
    x0 = int(cx - sw * 0.5)
    y0 = int(cy - sh * 0.5)
    fx0, fy0 = max(0, x0), max(0, y0)
    fx1, fy1 = min(W, x0 + sw), min(H, y0 + sh)
    if fx1 <= fx0 or fy1 <= fy0:
        return
    sx0, sy0 = fx0 - x0, fy0 - y0
    sx1, sy1 = sx0 + (fx1 - fx0), sy0 + (fy1 - fy0)
    frame[fy0:fy1, fx0:fx1] += sprite[sy0:sy1, sx0:sx1] * gain


def render_scene_layer(loaded, idx, t, pulse_sprite_cache):
    _, t0, t1, c0, c1, pulse = SCENES[idx]
    u = smoothstep((t - t0) / max(0.001, (t1 - t0)))
    z = c0[0] + (c1[0] - c0[0]) * u
    cx = c0[1] + (c1[1] - c0[1]) * u
    cy = c0[2] + (c1[2] - c0[2]) * u
    im = crop_ken_burns(loaded[idx], z, cx, cy)
    arr = np.asarray(im, dtype=np.float32) / 255.0

    # Synced heartbeat radial shimmer (1.15 Hz matching audio!)
    if pulse is not None:
        beat_phase = (t * 1.15) % 1.0
        beat = math.exp(-((beat_phase - 0.12) / 0.06) ** 2) + 0.65 * math.exp(-((beat_phase - 0.28) / 0.065) ** 2)
        px, py, pcol = pulse
        key = (pcol, idx)
        if key not in pulse_sprite_cache:
            pulse_sprite_cache[key] = make_glow_sprite(420, pcol)
        add_sprite(arr, pulse_sprite_cache[key], px * W, py * H, 0.14 + 0.22 * beat)
    return arr


def main():
    os.makedirs(os.path.dirname(OUT_MP4), exist_ok=True)
    loaded = [load_cover_image(s[0]) for s in SCENES]
    vig = make_vignette()
    pulse_cache = {}

    # Build ambient drifting golden fireflies + tiny pink/ruby glowing hearts
    rng = np.random.default_rng(2026)
    sprites = [
        make_glow_sprite(26, (255, 224, 145)),   # warm gold spark
        make_glow_sprite(38, (255, 198, 125)),   # soft lantern firefly
        make_glow_sprite(22, (255, 130, 165)),   # rose sparkle
        make_heart_sprite(30, (255, 110, 145)),  # delicate mini glowing heart
        make_heart_sprite(42, (255, 175, 140)),  # rose-gold mini heart
    ]
    particles = []
    for i in range(44):
        sp_idx = 3 if i % 9 == 0 else (4 if i % 13 == 0 else i % 3)
        particles.append({
            "x0": rng.uniform(0.04, 0.96) * W,
            "y0": rng.uniform(0.0, 1.0) * H,
            "vy": rng.uniform(28.0, 82.0),         # float upward
            "sway": rng.uniform(14.0, 42.0),       # gentle breeze sway
            "freq": rng.uniform(0.55, 1.25),
            "phase": rng.uniform(0.0, 6.28),
            "twinkle": rng.uniform(1.6, 3.8),
            "gain": rng.uniform(0.28, 0.72),
            "sp": sp_idx,
        })

    # Stream raw frames directly to FFmpeg 7.0.2-static (zero temp PNG bloat!)
    cmd = [
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-i", AUDIO,
        "-vf", "format=yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-profile:v", "high", "-level", "4.1",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        OUT_MP4,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    # Also save 6-beat contact sheet for visual QA
    qa_frames = {}
    qa_targets = {36, 128, 212, 294, 376, 456}

    for f in range(TOTAL):
        t = f / FPS
        # Pick active scene
        idx = len(SCENES) - 1
        for k, s in enumerate(SCENES):
            if t < s[2]:
                idx = k
                break

        frame = render_scene_layer(loaded, idx, t, pulse_cache)

        # Smooth cross-dissolve into next scene over final XFADE seconds of each shot
        t_end = SCENES[idx][2]
        if idx < len(SCENES) - 1 and t >= t_end - XFADE:
            a = smoothstep((t - (t_end - XFADE)) / XFADE)
            nxt = render_scene_layer(loaded, idx + 1, t, pulse_cache)
            frame = frame * (1.0 - a) + nxt * a
            # Tiny warm golden bloom kiss across transition midpoint
            kiss = math.sin(a * math.pi) * 0.055
            frame += np.array([kiss * 1.0, kiss * 0.65, kiss * 0.52], dtype=np.float32)

        # Live upward-drifting glowing fireflies & mini hearts
        # Surge density slightly during climax & embrace (t >= 13.5s)
        surge = 1.0 + 0.55 * smoothstep((t - 13.0) / 3.0)
        for p in particles:
            px = p["x0"] + p["sway"] * math.sin(t * p["freq"] + p["phase"])
            py = (p["y0"] - p["vy"] * t) % (H + 80) - 40
            tw = 0.45 + 0.55 * math.sin(t * p["twinkle"] + p["phase"])
            # Fade near very bottom/top edges
            edge = min(1.0, max(0.0, (py + 20) / 160.0)) * min(1.0, max(0.0, (H - py) / 120.0))
            g = p["gain"] * tw * edge * surge
            if g > 0.03:
                add_sprite(frame, sprites[p["sp"]], px, py, g)

        # Gentle cinematic vignette
        frame *= vig

        # Soft dreamy fade-in (0.35s) & fade-out (0.50s)
        fade = 1.0
        if t < 0.35:
            fade = smoothstep(t / 0.35)
        elif t > DUR - 0.50:
            fade = smoothstep((DUR - t) / 0.50)
        frame *= fade

        u8 = np.clip(frame * 255.0, 0, 255).astype(np.uint8)
        proc.stdin.write(u8.tobytes())

        if f in qa_targets:
            qa_frames[f] = Image.fromarray(u8)

        if (f + 1) % 120 == 0:
            print(f"ENCODED {f + 1}/{TOTAL} frames ({(f + 1) / TOTAL * 100:.0f}%)", flush=True)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg exited with code {rc}")

    # Save 3x2 contact sheet from actual encoded frames
    ordered = [qa_frames[k] for k in sorted(qa_frames.keys())]
    sheet = Image.new("RGB", (270 * 3, 480 * 2))
    for i, im in enumerate(ordered):
        sheet.paste(im.resize((270, 480), Image.Resampling.LANCZOS), ((i % 3) * 270, (i // 3) * 480))
    sheet_path = "/home/antigravity/projects/runaway_heart_3d/out/pixar_contact_sheet.png"
    sheet.save(sheet_path)
    qa_frames[376].save("/home/antigravity/projects/runaway_heart_3d/out/pixar_poster.png")
    print(f"DONE -> {OUT_MP4}")


if __name__ == "__main__":
    main()
