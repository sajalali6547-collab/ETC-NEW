"""Synthesize a 6.0s eerie midnight soundscape for the Sculta + Blender 3D railway lantern demo.

Syncs rusty iron-hook creaks to the lantern's 3.0s pendulum swing extremes (0.75, 2.25, 3.75, 5.25s)
and masters to -14 LUFS via two-pass ffmpeg loudnorm.
"""

import json
import os
import re
import subprocess
import wave
import numpy as np

SR = 48000
DUR = 6.0
N = int(SR * DUR)
OUT_DIR = os.path.abspath("runs/blender_lantern_demo")
RAW_WAV = os.path.join(OUT_DIR, "sfx_raw.wav")
MASTER_WAV = os.path.join(OUT_DIR, "sfx_6s.wav")
os.makedirs(OUT_DIR, exist_ok=True)


def fast_moving_avg(x: np.ndarray, win: int) -> np.ndarray:
    """O(N) moving average via cumsum."""
    win = max(1, int(win))
    cs = np.cumsum(np.pad(x.astype(np.float64), (win, 0), mode="edge"))
    return ((cs[win:] - cs[:-win]) / win).astype(np.float32)


def bandpass_fft(x: np.ndarray, lo_hz: float, hi_hz: float, sr: int = SR) -> np.ndarray:
    freqs = np.fft.rfftfreq(len(x), 1.0 / sr)
    spec = np.fft.rfft(x)
    # Smooth cosine rolloff
    mask = np.ones_like(freqs, dtype=np.float64)
    if lo_hz > 0:
        w = max(20.0, lo_hz * 0.35)
        low_t = np.clip((freqs - (lo_hz - w)) / w, 0.0, 1.0)
        mask *= 0.5 - 0.5 * np.cos(np.pi * low_t)
    if hi_hz < sr / 2:
        w = max(60.0, hi_hz * 0.30)
        hi_t = np.clip(((hi_hz + w) - freqs) / w, 0.0, 1.0)
        mask *= 0.5 - 0.5 * np.cos(np.pi * hi_t)
    return np.fft.irfft(spec * mask, n=len(x)).astype(np.float32)


rng = np.random.default_rng(42)
t = np.arange(N, dtype=np.float64) / SR

# 1. Eerie low station drone (minor-2nd haunted tension, slow breathing)
breath = 0.72 + 0.28 * np.sin(2.0 * np.pi * t / 6.0 - 0.4)
drone_l = (
    0.26 * np.sin(2.0 * np.pi * 65.41 * t + 0.12 * np.sin(2.0 * np.pi * 0.42 * t))
    + 0.14 * np.sin(2.0 * np.pi * 98.00 * t + 0.08 * np.sin(2.0 * np.pi * 0.31 * t))
    + 0.07 * np.sin(2.0 * np.pi * 138.59 * t)  # subtle eerie tritone/b2 shimmer
    + 0.04 * np.sin(2.0 * np.pi * 261.63 * t) * np.maximum(0.0, np.sin(2.0 * np.pi * 0.25 * t)) ** 1.5
) * breath
drone_r = (
    0.26 * np.sin(2.0 * np.pi * 65.65 * t + 0.15 * np.sin(2.0 * np.pi * 0.38 * t + 0.5))
    + 0.14 * np.sin(2.0 * np.pi * 97.70 * t + 0.09 * np.sin(2.0 * np.pi * 0.29 * t + 0.8))
    + 0.07 * np.sin(2.0 * np.pi * 138.20 * t)
    + 0.04 * np.sin(2.0 * np.pi * 262.10 * t) * np.maximum(0.0, np.sin(2.0 * np.pi * 0.25 * t + 0.3)) ** 1.5
) * breath

# 2. Night wind whisper (stereo drifting bandpass noise)
wind_raw_l = rng.standard_normal(N).astype(np.float32)
wind_raw_r = rng.standard_normal(N).astype(np.float32)
wind_env_l = 0.55 + 0.45 * np.sin(2.0 * np.pi * 0.22 * t + 0.3)
wind_env_r = 0.55 + 0.45 * np.sin(2.0 * np.pi * 0.19 * t + 1.4)
wind_l = bandpass_fft(wind_raw_l, 180.0, 950.0) * wind_env_l * 0.18
wind_r = bandpass_fft(wind_raw_r, 200.0, 1020.0) * wind_env_r * 0.18

# 3. Light midnight drizzle on wet wooden platform
rain_l = bandpass_fft(rng.standard_normal(N).astype(np.float32), 2400.0, 9500.0) * 0.065
rain_r = bandpass_fft(rng.standard_normal(N).astype(np.float32), 2500.0, 9800.0) * 0.065

# 4. Flame whisper/flutter (subtle organic crackle synced to optical flicker)
flk_env = 0.5 + 0.5 * np.sin(11.3 * t) * np.sin(4.7 * t)
flame_noise = bandpass_fft(rng.standard_normal(N).astype(np.float32), 450.0, 2600.0) * (0.015 + 0.025 * flk_env)

# 5. Rusty iron-hook creaks synced to lantern pendulum swing extremes (period 3.0s)
creak_l = np.zeros(N, dtype=np.float64)
creak_r = np.zeros(N, dtype=np.float64)
creak_events = [
    (0.68, 0.28, -0.35, 1.00, 620.0, 480.0),   # peak left swing
    (2.18, 0.24, +0.35, 0.85, 710.0, 560.0),   # peak right swing
    (3.68, 0.30, -0.25, 0.92, 590.0, 430.0),   # peak left swing
    (5.18, 0.22, +0.28, 0.78, 690.0, 520.0),   # peak right swing
]
for t0, dur_c, pan, amp, f_start, f_end in creak_events:
    i0 = int(t0 * SR)
    m = int(dur_c * SR)
    if i0 + m > N:
        m = N - i0
    tau = np.arange(m, dtype=np.float64) / SR
    u = tau / max(1e-6, dur_c)
    # Stick-slip metallic pitch sweep + micro-rasp amplitude modulation
    freq = f_start + (f_end - f_start) * u + 45.0 * np.sin(2.0 * np.pi * 24.0 * tau)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    rasp = 0.55 + 0.45 * np.maximum(0.0, np.sin(2.0 * np.pi * 38.0 * tau + 0.4)) ** 2.0
    env = np.sin(np.pi * np.clip(u, 0.0, 1.0)) ** 1.4
    sig = (
        0.55 * np.sin(phase)
        + 0.30 * np.sin(2.03 * phase + 0.5)
        + 0.15 * np.sin(3.41 * phase + 1.1)
    ) * env * rasp * amp * 0.11
    # Gentle bandpass feel via gain split
    g_l = np.sqrt(0.5 * (1.0 - pan))
    g_r = np.sqrt(0.5 * (1.0 + pan))
    creak_l[i0:i0 + m] += sig * g_l
    creak_r[i0:i0 + m] += sig * g_r

# 6. Soft distant haunted station bell toll right at 0.35s for cinematic hook
bell_i0 = int(0.35 * SR)
bell_m = N - bell_i0
bt = np.arange(bell_m, dtype=np.float64) / SR
bell = (
    0.55 * np.sin(2.0 * np.pi * 293.66 * bt) * np.exp(-bt / 2.2)
    + 0.28 * np.sin(2.0 * np.pi * 587.33 * bt) * np.exp(-bt / 1.5)
    + 0.17 * np.sin(2.0 * np.pi * 704.00 * bt) * np.exp(-bt / 1.1)  # metallic inharmonic partial
    + 0.10 * np.sin(2.0 * np.pi * 1190.0 * bt) * np.exp(-bt / 0.65)
) * (1.0 - np.exp(-bt / 0.008)) * 0.20

mix_l = drone_l + wind_l + rain_l + flame_noise + creak_l
mix_r = drone_r + wind_r + rain_r + flame_noise * 0.92 + creak_r
mix_l[bell_i0:] += bell * 0.85
mix_r[bell_i0:] += bell * 1.00

# Master fade in/out
fade_in = np.clip(t / 0.22, 0.0, 1.0)
fade_out = np.clip((DUR - t) / 0.45, 0.0, 1.0)
env_m = np.sin(0.5 * np.pi * fade_in) * np.sin(0.5 * np.pi * fade_out)

mix_l = np.nan_to_num(mix_l * env_m, nan=0.0, posinf=0.0, neginf=0.0)
mix_r = np.nan_to_num(mix_r * env_m, nan=0.0, posinf=0.0, neginf=0.0)

peak = max(1e-6, float(max(np.max(np.abs(mix_l)), np.max(np.abs(mix_r)))))
if peak > 0.9:
    mix_l *= 0.9 / peak
    mix_r *= 0.9 / peak

inter = np.empty(N * 2, dtype=np.int16)
inter[0::2] = np.clip(mix_l * 32767.0, -32767, 32767).astype(np.int16)
inter[1::2] = np.clip(mix_r * 32767.0, -32767, 32767).astype(np.int16)

with wave.open(RAW_WAV, "wb") as wf:
    wf.setnchannels(2)
    wf.setsampwidth(2)
    wf.setframerate(SR)
    wf.writeframes(inter.tobytes())

# Two-pass loudnorm to -14 LUFS, -1.0 dBTP
p1 = subprocess.run(
    [
        "ffmpeg", "-y", "-hide_banner", "-i", RAW_WAV,
        "-af", "loudnorm=I=-14:TP=-1.0:LRA=7:print_format=json",
        "-f", "null", "-",
    ],
    capture_output=True, text=True, check=True,
)
m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.S)
if not m:
    raise RuntimeError(f"Could not parse loudnorm JSON:\n{p1.stderr[-600:]}")
stats = json.loads(m.group(0))

af2 = (
    f"loudnorm=I=-14:TP=-1.0:LRA=7"
    f":measured_I={stats['input_i']}"
    f":measured_TP={stats['input_tp']}"
    f":measured_LRA={stats['input_lra']}"
    f":measured_thresh={stats['input_thresh']}"
    f":offset={stats['target_offset']}"
    f":linear=true"
)
subprocess.run(
    [
        "ffmpeg", "-y", "-hide_banner", "-i", RAW_WAV,
        "-af", af2, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", MASTER_WAV,
    ],
    check=True,
)

# Verify output loudness
p3 = subprocess.run(
    [
        "ffmpeg", "-y", "-hide_banner", "-i", MASTER_WAV,
        "-af", "ebur128=framelog=quiet", "-f", "null", "-",
    ],
    capture_output=True, text=True, check=True,
)
print(f"Wrote {MASTER_WAV} (raw peak={peak:.3f}, input_i={stats['input_i']})")
for line in p3.stderr.splitlines():
    if "I:" in line or "Peak:" in line or "LRA:" in line:
        print(" ", line.strip())
