"""Synthesize a 16.0s frame-synced eerie horror soundscape for the 9:16 1-Rule Railway Lantern Loop.

Synced to scripts/render_lantern_loop_9x16.py (384 frames @ 24 fps):
  - 0.0-4.95s:  Empty platform, gentle wind/drizzle, clock ticks, hook creaks at t=1.0, 3.0.
  - 4.95s:      Cycle 2 reveal boom (figure far back), slow heartbeat starts.
  - 8.95s:      Cycle 3 reveal boom (figure closer, tilted head), clock ticks stutter/speed up.
  - 13.08-13.42: Flame blackout flicker + riser into huge close-up reveal at 13.25s!
  - 14.55-15.33: Lunge shriek/sub-drop + fast pounding heartbeat.
  - 15.33-15.66: Hard silence blackout -> soft reignite spark at 15.68s into seamless loop!
Mastered to -14 LUFS via two-pass ffmpeg loudnorm.
"""

import json
import os
import re
import subprocess
import wave
import numpy as np

SR = 48000
DUR = 16.0
N = int(SR * DUR)
OUT_DIR = os.path.abspath("runs/horror_loop_9x16")
RAW_WAV = os.path.join(OUT_DIR, "sfx_raw.wav")
MASTER_WAV = os.path.join(OUT_DIR, "sfx_16s.wav")
os.makedirs(OUT_DIR, exist_ok=True)


def bandpass_fft(x: np.ndarray, lo_hz: float, hi_hz: float, sr: int = SR) -> np.ndarray:
    freqs = np.fft.rfftfreq(len(x), 1.0 / sr)
    spec = np.fft.rfft(x)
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


def add_stereo(buf_l, buf_r, t0, sig, pan=0.0):
    i0 = int(t0 * SR)
    if i0 < 0 or i0 >= N:
        return
    m = min(len(sig), N - i0)
    g_l = np.sqrt(0.5 * (1.0 - pan))
    g_r = np.sqrt(0.5 * (1.0 + pan))
    buf_l[i0:i0 + m] += sig[:m] * g_l
    buf_r[i0:i0 + m] += sig[:m] * g_r


rng = np.random.default_rng(13)
t = np.arange(N, dtype=np.float64) / SR

# 1. Seamless low haunted railway station drone (integer cycles over 16s!)
tension = np.clip((t - 3.5) / 11.5, 0.0, 1.0)
breath = 0.72 + 0.28 * np.sin(2.0 * np.pi * t / 8.0)
drone_l = (
    0.22 * np.sin(2.0 * np.pi * 55.0 * t + 0.12 * np.sin(2.0 * np.pi * t / 4.0))
    + 0.11 * np.sin(2.0 * np.pi * 82.5 * t)
    + (0.04 + 0.09 * tension) * np.sin(2.0 * np.pi * 116.5 * t)  # eerie minor-2nd/tritone creep
    + 0.05 * tension * np.sin(2.0 * np.pi * 233.0 * t) * np.maximum(0.0, np.sin(2.0 * np.pi * 0.5 * t)) ** 1.6
) * breath
drone_r = (
    0.22 * np.sin(2.0 * np.pi * 55.25 * t + 0.14 * np.sin(2.0 * np.pi * t / 4.0 + 0.6))
    + 0.11 * np.sin(2.0 * np.pi * 82.25 * t)
    + (0.04 + 0.09 * tension) * np.sin(2.0 * np.pi * 116.0 * t)
    + 0.05 * tension * np.sin(2.0 * np.pi * 234.0 * t) * np.maximum(0.0, np.sin(2.0 * np.pi * 0.5 * t + 0.35)) ** 1.6
) * breath

# 2. Midnight wind + drizzle
wind_l = bandpass_fft(rng.standard_normal(N).astype(np.float32), 180.0, 920.0) * (0.55 + 0.45 * np.sin(2.0 * np.pi * t / 8.0)) * 0.16
wind_r = bandpass_fft(rng.standard_normal(N).astype(np.float32), 200.0, 990.0) * (0.55 + 0.45 * np.sin(2.0 * np.pi * t / 8.0 + 1.2)) * 0.16
rain_l = bandpass_fft(rng.standard_normal(N).astype(np.float32), 2400.0, 9400.0) * 0.055
rain_r = bandpass_fft(rng.standard_normal(N).astype(np.float32), 2500.0, 9700.0) * 0.055

mix_l = drone_l + wind_l + rain_l
mix_r = drone_r + wind_r + rain_r

# 3. Rusty iron-hook creaks synced to pendulum swing extremes (1, 3, 5, 7, 9, 11, 13s)
for idx, tc in enumerate([1.0, 3.0, 5.0, 7.0, 9.0, 11.0, 13.0]):
    dc = 0.27
    m = int(dc * SR)
    tau = np.arange(m, dtype=np.float64) / SR
    u = tau / dc
    pan = -0.35 if idx % 2 == 0 else 0.35
    f0 = 610.0 - 18.0 * idx
    freq = f0 - 130.0 * u + 42.0 * np.sin(2.0 * np.pi * 24.0 * tau)
    ph = 2.0 * np.pi * np.cumsum(freq) / SR
    rasp = 0.55 + 0.45 * np.maximum(0.0, np.sin(2.0 * np.pi * 38.0 * tau)) ** 2.0
    env = np.sin(np.pi * np.clip(u, 0.0, 1.0)) ** 1.4
    sig = (0.55 * np.sin(ph) + 0.30 * np.sin(2.04 * ph) + 0.15 * np.sin(3.38 * ph)) * env * rasp * 0.11
    add_stereo(mix_l, mix_r, tc - 0.12, sig, pan)

# 4. Haunted Station Clock ticks (1s regular -> accelerates backward during Cycle 3-4)
tick_times = [0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5, 8.5]
cur = 9.15
dt_t = 0.62
while cur < 15.15:
    tick_times.append(cur)
    dt_t = max(0.20, dt_t * 0.89)
    cur += dt_t
for i, tt in enumerate(tick_times):
    m = int(0.055 * SR)
    tau = np.arange(m, dtype=np.float64) / SR
    f_tk = 1480.0 if i % 2 == 0 else 1180.0
    sig = (np.sin(2.0 * np.pi * f_tk * tau) + 0.45 * np.sin(2.0 * np.pi * f_tk * 2.15 * tau)) * np.exp(-tau / 0.008) * (0.075 + 0.04 * (tt / 16.0))
    add_stereo(mix_l, mix_r, tt, sig, 0.05 if i % 2 == 0 else -0.05)

# 5. Deep Accelerating Heartbeat (starts at Cycle 2 t=5.0s, pounding by lunge!)
def add_heartbeat(t_hit, amp):
    for off, f_b, g in [(0.0, 56.0, 1.0), (0.21, 48.0, 0.68)]:
        m = int(0.18 * SR)
        tau = np.arange(m, dtype=np.float64) / SR
        freq = f_b * (1.0 - 0.35 * (tau / 0.18))
        ph = 2.0 * np.pi * np.cumsum(freq) / SR
        sig = np.sin(ph) * (1.0 - np.exp(-tau / 0.008)) * np.exp(-tau / 0.065) * amp * g
        add_stereo(mix_l, mix_r, t_hit + off, sig, 0.0)

hb_t = 5.0
hb_gap = 1.15
while hb_t < 15.20:
    amp = 0.14 + 0.30 * ((hb_t - 5.0) / 10.2)
    add_heartbeat(hb_t, amp)
    hb_gap = max(0.42, hb_gap * 0.90)
    hb_t += hb_gap

# 6. Sub-bass teleport booms & horror stings synced to exact reveal frames!
def add_boom(t0, dur_b, f_start, f_end, amp, screech=False):
    m = int(dur_b * SR)
    tau = np.arange(m, dtype=np.float64) / SR
    u = tau / dur_b
    freq = f_start * ((f_end / f_start) ** u)
    ph = 2.0 * np.pi * np.cumsum(freq) / SR
    sig = (0.75 * np.sin(ph) + 0.25 * np.tanh(2.2 * np.sin(ph))) * (1.0 - np.exp(-tau / 0.012)) * np.exp(-tau / (dur_b * 0.38)) * amp
    if screech:
        # Chilling bowed-metal dissonant horror chord on Cycle 4 reveal/lunge
        sc = (
            0.35 * np.sin(2.0 * np.pi * 622.25 * tau + 0.6 * np.sin(2.0 * np.pi * 19.0 * tau))
            + 0.30 * np.sin(2.0 * np.pi * 659.25 * tau)
            + 0.20 * np.sin(2.0 * np.pi * 1318.5 * tau)
        ) * (1.0 - np.exp(-tau / 0.03)) * np.exp(-tau / (dur_b * 0.55)) * amp * 0.42
        sig = sig + sc
    add_stereo(mix_l, mix_r, t0, sig, 0.0)

# Distant haunted station bell at 0.25s (instant opening hook!)
bell_m = int(2.8 * SR)
bt = np.arange(bell_m, dtype=np.float64) / SR
bell = (
    0.55 * np.sin(2.0 * np.pi * 293.66 * bt) * np.exp(-bt / 1.8)
    + 0.28 * np.sin(2.0 * np.pi * 587.33 * bt) * np.exp(-bt / 1.2)
    + 0.16 * np.sin(2.0 * np.pi * 704.00 * bt) * np.exp(-bt / 0.9)
) * (1.0 - np.exp(-bt / 0.008)) * 0.19
add_stereo(mix_l, mix_r, 0.25, bell, 0.12)

# Cycle 2 subtle reveal boom (t=4.95s)
add_boom(4.95, 1.4, 95.0, 34.0, 0.28, screech=False)
# Cycle 3 sharper reveal boom (t=8.95s)
add_boom(8.95, 1.6, 118.0, 32.0, 0.38, screech=True)

# Riser right into Cycle 4 blackout flicker (12.0 -> 13.25s)
ris_m = int(1.25 * SR)
rt = np.arange(ris_m, dtype=np.float64) / SR
ru = rt / 1.25
r_noise = bandpass_fft(rng.standard_normal(ris_m).astype(np.float32), 250.0, 3800.0) * (ru ** 2.2) * 0.16
r_tone = np.sin(2.0 * np.pi * np.cumsum(90.0 + 360.0 * (ru ** 2.0)) / SR) * (ru ** 2.0) * 0.14
add_stereo(mix_l, mix_r, 12.0, r_noise + r_tone, 0.0)

# Cycle 4 MASSIVE close-up reveal slam (t=13.25s)
add_boom(13.25, 1.9, 140.0, 28.0, 0.52, screech=True)
# Final lunge shriek (t=14.55s)
add_boom(14.55, 0.85, 165.0, 36.0, 0.58, screech=True)

# 7. Flame extinguish click/whoosh at 15.33s + pitch blackout silence + reignite spark at 15.68s
blk_i0, blk_i1 = int(15.33 * SR), int(15.66 * SR)
fade_blk = np.linspace(1.0, 0.03, int(0.06 * SR))
mix_l[blk_i0:blk_i0 + len(fade_blk)] *= fade_blk
mix_r[blk_i0:blk_i0 + len(fade_blk)] *= fade_blk
mix_l[blk_i0 + len(fade_blk):blk_i1] *= 0.03
mix_r[blk_i0 + len(fade_blk):blk_i1] *= 0.03
# Soft snap-spark at 15.68s
sp_m = int(0.16 * SR)
st = np.arange(sp_m, dtype=np.float64) / SR
spark = bandpass_fft(rng.standard_normal(sp_m).astype(np.float32), 900.0, 5200.0) * np.exp(-st / 0.03) * 0.14
add_stereo(mix_l, mix_r, 15.68, spark, 0.0)

# Clean micro-fade edges for zero-click looping
edge = int(0.05 * SR)
mix_l[:edge] *= np.linspace(0.2, 1.0, edge)
mix_r[:edge] *= np.linspace(0.2, 1.0, edge)
mix_l[-edge:] *= np.linspace(1.0, 0.2, edge)
mix_r[-edge:] *= np.linspace(1.0, 0.2, edge)

mix_l = np.nan_to_num(mix_l, nan=0.0, posinf=0.0, neginf=0.0)
mix_r = np.nan_to_num(mix_r, nan=0.0, posinf=0.0, neginf=0.0)
peak = max(1e-6, float(max(np.max(np.abs(mix_l)), np.max(np.abs(mix_r)))))
if peak > 0.90:
    mix_l *= 0.90 / peak
    mix_r *= 0.90 / peak

inter = np.empty(N * 2, dtype=np.int16)
inter[0::2] = np.clip(mix_l * 32767.0, -32767, 32767).astype(np.int16)
inter[1::2] = np.clip(mix_r * 32767.0, -32767, 32767).astype(np.int16)
with wave.open(RAW_WAV, "wb") as wf:
    wf.setnchannels(2)
    wf.setsampwidth(2)
    wf.setframerate(SR)
    wf.writeframes(inter.tobytes())

# Two-pass loudnorm to -14 LUFS
p1 = subprocess.run(
    ["ffmpeg", "-y", "-hide_banner", "-i", RAW_WAV, "-af", "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json", "-f", "null", "-"],
    capture_output=True, text=True, check=True,
)
m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.S)
stats = json.loads(m.group(0))
af2 = (
    f"loudnorm=I=-14:TP=-1.0:LRA=11"
    f":measured_I={stats['input_i']}:measured_TP={stats['input_tp']}"
    f":measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}"
    f":offset={stats['target_offset']}:linear=true"
)
subprocess.run(["ffmpeg", "-y", "-hide_banner", "-i", RAW_WAV, "-af", af2, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", MASTER_WAV], check=True)
p3 = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-i", MASTER_WAV, "-af", "ebur128=framelog=quiet", "-f", "null", "-"], capture_output=True, text=True, check=True)
print(f"Wrote {MASTER_WAV} (raw peak={peak:.3f}, input_i={stats['input_i']})")
for line in p3.stderr.splitlines():
    if "I:" in line or "LRA:" in line:
        print(" ", line.strip())
